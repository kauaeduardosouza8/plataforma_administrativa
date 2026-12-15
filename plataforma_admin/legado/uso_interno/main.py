"""Interface PySide6 para o controle de produtos de uso interno."""

import ctypes
import json
import math
import os
import re
import sqlite3
import sys
from datetime import datetime

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence
from plataforma_admin.icons import MonochromeToolButton
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

try:
    from PIL import Image
except ImportError:
    Image = None


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "farmacia_uso_interno.db")
CONFIG_PATH = os.path.join(BASE_DIR, "configuracoes_uso_interno.json")
ICON_PATH = os.path.join(BASE_DIR, "gemini-svg.ico")
DATE_FORMAT = "%d/%m/%Y %H:%M"
DEFAULT_ACCENT = "#D6A27E"
WINDOWS_APP_ID = "PlataformaAdmin.ControleUsoInterno.Farmacia.3"


def normalize_barcode(value):
    """Mantém zeros à esquerda e remove apenas espaços externos."""
    return str(value or "").strip()


def normalize_product_description(value):
    """Padroniza o nome do produto em letras maiúsculas."""
    return str(value or "").strip().upper()


def display_quantity(value):
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:.3f}".rstrip("0").rstrip(".").replace(".", ",")


def contrast_text(color):
    value = QColor(color)
    luminance = (
        0.2126 * value.red()
        + 0.7152 * value.green()
        + 0.0722 * value.blue()
    )
    return "#17181B" if luminance > 155 else "#FFFFFF"


def adjusted_color(color, factor):
    value = QColor(color)
    return QColor(
        max(0, min(255, int(value.red() * factor))),
        max(0, min(255, int(value.green() * factor))),
        max(0, min(255, int(value.blue() * factor))),
    ).name().upper()


class Database:
    def __init__(self, path=DB_PATH):
        self.connection = sqlite3.connect(path)
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_schema()
        self._migrate_historical_products()
        self._normalize_existing_product_descriptions()
        self._consolidate_duplicate_items()
        self._repair_active_lists()

    def _create_schema(self):
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS Listas (
                ID_Lista INTEGER PRIMARY KEY AUTOINCREMENT,
                Numero_Lista INTEGER NOT NULL UNIQUE,
                Data_Abertura TEXT NOT NULL,
                Data_Fechamento TEXT,
                Status TEXT NOT NULL DEFAULT 'Ativa'
                    CHECK (Status IN ('Ativa', 'Fechada'))
            );
            CREATE TABLE IF NOT EXISTS Uso_Interno (
                ID_Item INTEGER PRIMARY KEY AUTOINCREMENT,
                ID_Lista INTEGER NOT NULL,
                Codigo_Barras TEXT,
                Descricao TEXT NOT NULL,
                Categoria TEXT,
                Quantidade REAL NOT NULL CHECK (Quantidade > 0),
                Data_Lancamento TEXT NOT NULL,
                ID_Produto INTEGER,
                ID_Categoria INTEGER,
                FOREIGN KEY (ID_Lista) REFERENCES Listas(ID_Lista)
                    ON DELETE RESTRICT
            );
            CREATE TABLE IF NOT EXISTS Categorias (
                ID_Categoria INTEGER PRIMARY KEY AUTOINCREMENT,
                Nome TEXT NOT NULL COLLATE NOCASE UNIQUE,
                Descricao TEXT NOT NULL DEFAULT '',
                Cor TEXT NOT NULL DEFAULT '#7C808A',
                Ativa INTEGER NOT NULL DEFAULT 1
                    CHECK (Ativa IN (0, 1)),
                Sistema INTEGER NOT NULL DEFAULT 0
                    CHECK (Sistema IN (0, 1)),
                Data_Cadastro TEXT NOT NULL,
                Data_Atualizacao TEXT NOT NULL,
                CHECK (LENGTH(TRIM(Nome)) > 0)
            );
            CREATE TABLE IF NOT EXISTS Produtos (
                ID_Produto INTEGER PRIMARY KEY AUTOINCREMENT,
                Codigo_Barras TEXT NOT NULL COLLATE NOCASE UNIQUE,
                Descricao TEXT NOT NULL,
                ID_Categoria INTEGER NOT NULL,
                Data_Cadastro TEXT NOT NULL,
                Data_Atualizacao TEXT NOT NULL,
                CHECK (LENGTH(TRIM(Codigo_Barras)) > 0),
                CHECK (LENGTH(TRIM(Descricao)) > 0),
                FOREIGN KEY (ID_Categoria)
                    REFERENCES Categorias(ID_Categoria)
                    ON DELETE RESTRICT
            );
            CREATE INDEX IF NOT EXISTS idx_uso_lista
                ON Uso_Interno(ID_Lista);
        """)
        self._seed_default_categories()
        usage_columns = {
            row[1] for row in self.connection.execute(
                "PRAGMA table_info(Uso_Interno)"
            )
        }
        if "ID_Produto" not in usage_columns:
            self.connection.execute(
                "ALTER TABLE Uso_Interno ADD COLUMN ID_Produto INTEGER"
            )
        if "ID_Categoria" not in usage_columns:
            self.connection.execute(
                "ALTER TABLE Uso_Interno ADD COLUMN ID_Categoria INTEGER"
            )
        if "Categoria" not in usage_columns:
            self.connection.execute(
                "ALTER TABLE Uso_Interno ADD COLUMN Categoria TEXT"
            )
        product_columns = {
            row[1] for row in self.connection.execute(
                "PRAGMA table_info(Produtos)"
            )
        }
        if "ID_Categoria" not in product_columns:
            self.connection.execute(
                "ALTER TABLE Produtos ADD COLUMN ID_Categoria INTEGER"
            )
        default_category_id = self.default_category()[0]
        self.connection.execute(
            "UPDATE Produtos SET ID_Categoria=? "
            "WHERE ID_Categoria IS NULL",
            (default_category_id,),
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_uso_produto "
            "ON Uso_Interno(ID_Produto)"
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_uso_categoria "
            "ON Uso_Interno(ID_Categoria)"
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_produtos_categoria "
            "ON Produtos(ID_Categoria)"
        )
        self.connection.executescript("""
            CREATE TRIGGER IF NOT EXISTS trg_produto_categoria_insert
            BEFORE INSERT ON Produtos
            FOR EACH ROW
            WHEN NEW.ID_Categoria IS NULL OR NOT EXISTS (
                SELECT 1 FROM Categorias c
                WHERE c.ID_Categoria=NEW.ID_Categoria AND c.Ativa=1
            )
            BEGIN
                SELECT RAISE(ABORT, 'Categoria ativa obrigatoria');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_produto_categoria_update
            BEFORE UPDATE OF ID_Categoria ON Produtos
            FOR EACH ROW
            WHEN NEW.ID_Categoria IS NULL OR NOT EXISTS (
                SELECT 1 FROM Categorias c
                WHERE c.ID_Categoria=NEW.ID_Categoria AND c.Ativa=1
            )
            BEGIN
                SELECT RAISE(ABORT, 'Categoria ativa obrigatoria');
            END;
        """)
        self.connection.commit()

    def _seed_default_categories(self):
        if self.connection.execute(
            "SELECT COUNT(*) FROM Categorias"
        ).fetchone()[0]:
            return
        now = datetime.now().strftime(DATE_FORMAT)
        defaults = (
            (
                "Sem categoria",
                "Produtos importados que ainda precisam ser classificados.",
                "#7C808A",
                1,
            ),
            (
                "Ambulatoriais",
                "Materiais e produtos utilizados em atendimentos.",
                "#4F9C9A",
                0,
            ),
            (
                "Datas especiais",
                "Produtos utilizados em campanhas e ocasiões sazonais.",
                "#C9865B",
                0,
            ),
            (
                "Uso geral em loja",
                "Itens de consumo e apoio às rotinas da loja.",
                "#6B806D",
                0,
            ),
        )
        with self.connection:
            for name, description, color, system in defaults:
                self.connection.execute(
                    "INSERT OR IGNORE INTO Categorias "
                    "(Nome, Descricao, Cor, Ativa, Sistema, "
                    "Data_Cadastro, Data_Atualizacao) "
                    "VALUES (?, ?, ?, 1, ?, ?, ?)",
                    (name, description, color, system, now, now),
                )

    def _migrate_historical_products(self):
        now = datetime.now().strftime(DATE_FORMAT)
        default_category = self.default_category()
        default_category_id, default_category_name = (
            default_category[0],
            default_category[1],
        )
        latest_products = self.connection.execute("""
            SELECT TRIM(u.Codigo_Barras), TRIM(u.Descricao)
            FROM Uso_Interno u
            INNER JOIN (
                SELECT TRIM(Codigo_Barras) AS Codigo, MAX(ID_Item) AS ID_Item
                FROM Uso_Interno
                WHERE Codigo_Barras IS NOT NULL
                  AND LENGTH(TRIM(Codigo_Barras)) > 0
                GROUP BY TRIM(Codigo_Barras) COLLATE NOCASE
            ) latest ON latest.ID_Item = u.ID_Item
            ORDER BY u.ID_Item
        """).fetchall()
        with self.connection:
            for barcode, description in latest_products:
                self.connection.execute(
                    "INSERT OR IGNORE INTO Produtos "
                    "(Codigo_Barras, Descricao, ID_Categoria, "
                    "Data_Cadastro, Data_Atualizacao) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        barcode,
                        normalize_product_description(description),
                        default_category_id,
                        now,
                        now,
                    ),
                )
            self.connection.execute("""
                UPDATE Uso_Interno
                SET ID_Produto = (
                    SELECT p.ID_Produto
                    FROM Produtos p
                    WHERE p.Codigo_Barras =
                          TRIM(Uso_Interno.Codigo_Barras) COLLATE NOCASE
                )
                WHERE ID_Produto IS NULL
                  AND Codigo_Barras IS NOT NULL
                  AND LENGTH(TRIM(Codigo_Barras)) > 0
            """)
            self.connection.execute("""
                UPDATE Uso_Interno
                SET ID_Categoria = (
                        SELECT p.ID_Categoria FROM Produtos p
                        WHERE p.ID_Produto=Uso_Interno.ID_Produto
                    ),
                    Categoria = (
                        SELECT c.Nome
                        FROM Produtos p
                        INNER JOIN Categorias c
                            ON c.ID_Categoria=p.ID_Categoria
                        WHERE p.ID_Produto=Uso_Interno.ID_Produto
                    )
                WHERE ID_Produto IS NOT NULL
                  AND (ID_Categoria IS NULL OR Categoria IS NULL)
            """)
            self.connection.execute(
                "UPDATE Uso_Interno "
                "SET ID_Categoria=COALESCE(ID_Categoria, ?), "
                "Categoria=COALESCE(Categoria, ?) "
                "WHERE ID_Produto IS NOT NULL",
                (default_category_id, default_category_name),
            )

    def _normalize_existing_product_descriptions(self):
        """Converte nomes já salvos, inclusive no histórico, para maiúsculas."""
        product_updates = [
            (normalized, product_id)
            for product_id, description in self.connection.execute(
                "SELECT ID_Produto, Descricao FROM Produtos"
            )
            if (normalized := normalize_product_description(description))
            != description
        ]
        movement_updates = [
            (normalized, item_id)
            for item_id, description in self.connection.execute(
                "SELECT ID_Item, Descricao FROM Uso_Interno"
            )
            if (normalized := normalize_product_description(description))
            != description
        ]
        if not product_updates and not movement_updates:
            return
        with self.connection:
            self.connection.executemany(
                "UPDATE Produtos SET Descricao=? WHERE ID_Produto=?",
                product_updates,
            )
            self.connection.executemany(
                "UPDATE Uso_Interno SET Descricao=? WHERE ID_Item=?",
                movement_updates,
            )

    def _consolidate_duplicate_items(self):
        """Soma produtos repetidos dentro de cada lista ativa ou fechada."""
        registered_groups = self.connection.execute(
            "SELECT ID_Lista, ID_Produto, MAX(ID_Item), SUM(Quantidade) "
            "FROM Uso_Interno WHERE ID_Produto IS NOT NULL "
            "GROUP BY ID_Lista, ID_Produto HAVING COUNT(*) > 1"
        ).fetchall()
        manual_groups = self.connection.execute(
            "SELECT ID_Lista, Descricao, MAX(ID_Item), SUM(Quantidade) "
            "FROM Uso_Interno WHERE ID_Produto IS NULL "
            "AND (Codigo_Barras IS NULL OR LENGTH(TRIM(Codigo_Barras))=0) "
            "GROUP BY ID_Lista, Descricao COLLATE NOCASE "
            "HAVING COUNT(*) > 1"
        ).fetchall()
        if not registered_groups and not manual_groups:
            return

        with self.connection:
            for list_id, product_id, kept_item_id, total in registered_groups:
                self.connection.execute(
                    "UPDATE Uso_Interno SET Quantidade=? WHERE ID_Item=?",
                    (total, kept_item_id),
                )
                self.connection.execute(
                    "DELETE FROM Uso_Interno "
                    "WHERE ID_Lista=? AND ID_Produto=? AND ID_Item<>?",
                    (list_id, product_id, kept_item_id),
                )
            for list_id, description, kept_item_id, total in manual_groups:
                self.connection.execute(
                    "UPDATE Uso_Interno SET Quantidade=? WHERE ID_Item=?",
                    (total, kept_item_id),
                )
                self.connection.execute(
                    "DELETE FROM Uso_Interno WHERE ID_Lista=? "
                    "AND ID_Produto IS NULL "
                    "AND (Codigo_Barras IS NULL "
                    "OR LENGTH(TRIM(Codigo_Barras))=0) "
                    "AND Descricao=? COLLATE NOCASE AND ID_Item<>?",
                    (list_id, description, kept_item_id),
                )

    def _repair_active_lists(self):
        rows = self.connection.execute(
            "SELECT ID_Lista FROM Listas WHERE Status='Ativa' "
            "ORDER BY ID_Lista DESC"
        ).fetchall()
        if not rows:
            self.open_list()
        elif len(rows) > 1:
            now = datetime.now().strftime(DATE_FORMAT)
            stale_ids = [row[0] for row in rows[1:]]
            placeholders = ",".join("?" for _ in stale_ids)
            self.connection.execute(
                f"UPDATE Listas SET Status='Fechada', Data_Fechamento=? "
                f"WHERE ID_Lista IN ({placeholders})",
                (now, *stale_ids),
            )
            self.connection.commit()

    def open_list(self):
        next_number = self.connection.execute(
            "SELECT COALESCE(MAX(Numero_Lista), 0) + 1 FROM Listas"
        ).fetchone()[0]
        cursor = self.connection.execute(
            "INSERT INTO Listas (Numero_Lista, Data_Abertura) VALUES (?, ?)",
            (next_number, datetime.now().strftime(DATE_FORMAT)),
        )
        self.connection.commit()
        return cursor.lastrowid

    def active_list(self):
        return self.connection.execute(
            "SELECT ID_Lista, Numero_Lista, Data_Abertura FROM Listas "
            "WHERE Status='Ativa' ORDER BY ID_Lista DESC LIMIT 1"
        ).fetchone()

    def default_category(self):
        category = self.connection.execute(
            "SELECT ID_Categoria, Nome, Descricao, Cor, Ativa, Sistema "
            "FROM Categorias WHERE Sistema=1 ORDER BY ID_Categoria LIMIT 1"
        ).fetchone()
        if category:
            return category
        category = self.connection.execute(
            "SELECT ID_Categoria, Nome, Descricao, Cor, Ativa, Sistema "
            "FROM Categorias WHERE Ativa=1 ORDER BY ID_Categoria LIMIT 1"
        ).fetchone()
        if not category:
            raise RuntimeError("Não existe uma categoria ativa.")
        return category

    def category_by_id(self, category_id):
        return self.connection.execute(
            "SELECT ID_Categoria, Nome, Descricao, Cor, Ativa, Sistema "
            "FROM Categorias WHERE ID_Categoria=?",
            (category_id,),
        ).fetchone()

    def active_categories(self):
        return self.connection.execute(
            "SELECT ID_Categoria, Nome, Cor FROM Categorias "
            "WHERE Ativa=1 ORDER BY Sistema DESC, Nome COLLATE NOCASE"
        ).fetchall()

    def categories(self, search="", include_inactive=True):
        clauses = []
        params = []
        if search:
            clauses.append("(c.Nome LIKE ? OR c.Descricao LIKE ?)")
            term = f"%{search}%"
            params.extend((term, term))
        if not include_inactive:
            clauses.append("c.Ativa=1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.connection.execute(
            "SELECT c.ID_Categoria, c.Nome, c.Descricao, c.Cor, "
            "c.Ativa, c.Sistema, COUNT(p.ID_Produto) "
            "FROM Categorias c "
            "LEFT JOIN Produtos p ON p.ID_Categoria=c.ID_Categoria "
            f"{where} "
            "GROUP BY c.ID_Categoria "
            "ORDER BY c.Ativa DESC, c.Sistema DESC, c.Nome COLLATE NOCASE",
            params,
        ).fetchall()

    def create_category(self, name, description="", color="#7C808A"):
        name = str(name or "").strip()
        description = str(description or "").strip()
        color = str(color or "").upper()
        if not name:
            raise ValueError("O nome da categoria é obrigatório.")
        if not re.fullmatch(r"#[0-9A-F]{6}", color):
            raise ValueError("A cor da categoria é inválida.")
        now = datetime.now().strftime(DATE_FORMAT)
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO Categorias "
                "(Nome, Descricao, Cor, Ativa, Sistema, "
                "Data_Cadastro, Data_Atualizacao) "
                "VALUES (?, ?, ?, 1, 0, ?, ?)",
                (name, description, color, now, now),
            )
        return self.category_by_id(cursor.lastrowid)

    def update_category(self, category_id, name, description, color):
        category = self.category_by_id(category_id)
        if not category:
            raise ValueError("A categoria selecionada não existe mais.")
        name = str(name or "").strip()
        description = str(description or "").strip()
        color = str(color or "").upper()
        if not name:
            raise ValueError("O nome da categoria é obrigatório.")
        if not re.fullmatch(r"#[0-9A-F]{6}", color):
            raise ValueError("A cor da categoria é inválida.")
        with self.connection:
            self.connection.execute(
                "UPDATE Categorias "
                "SET Nome=?, Descricao=?, Cor=?, Data_Atualizacao=? "
                "WHERE ID_Categoria=?",
                (
                    name,
                    description,
                    color,
                    datetime.now().strftime(DATE_FORMAT),
                    category_id,
                ),
            )
            self.connection.execute(
                "UPDATE Uso_Interno SET Categoria=? "
                "WHERE ID_Categoria=? AND ID_Lista=("
                "SELECT ID_Lista FROM Listas "
                "WHERE Status='Ativa' ORDER BY ID_Lista DESC LIMIT 1"
                ")",
                (name, category_id),
            )
        return self.category_by_id(category_id)

    def set_category_active(
        self, category_id, active, replacement_id=None
    ):
        category = self.category_by_id(category_id)
        if not category:
            raise ValueError("A categoria selecionada não existe mais.")
        if category[5] and not active:
            raise ValueError("A categoria padrão não pode ser desativada.")
        if active:
            with self.connection:
                self.connection.execute(
                    "UPDATE Categorias SET Ativa=1, Data_Atualizacao=? "
                    "WHERE ID_Categoria=?",
                    (
                        datetime.now().strftime(DATE_FORMAT),
                        category_id,
                    ),
                )
            return self.category_by_id(category_id)

        product_count = self.connection.execute(
            "SELECT COUNT(*) FROM Produtos WHERE ID_Categoria=?",
            (category_id,),
        ).fetchone()[0]
        replacement = None
        if product_count:
            replacement = self.category_by_id(replacement_id)
            if (
                not replacement
                or replacement[0] == category_id
                or not replacement[4]
            ):
                raise ValueError(
                    "Escolha uma categoria ativa para receber os produtos."
                )
        with self.connection:
            if product_count:
                self.connection.execute(
                    "UPDATE Produtos SET ID_Categoria=?, "
                    "Data_Atualizacao=? WHERE ID_Categoria=?",
                    (
                        replacement[0],
                        datetime.now().strftime(DATE_FORMAT),
                        category_id,
                    ),
                )
                self.connection.execute(
                    "UPDATE Uso_Interno "
                    "SET ID_Categoria=?, Categoria=? "
                    "WHERE ID_Categoria=? AND ID_Lista=("
                    "SELECT ID_Lista FROM Listas "
                    "WHERE Status='Ativa' ORDER BY ID_Lista DESC LIMIT 1"
                    ")",
                    (replacement[0], replacement[1], category_id),
                )
            self.connection.execute(
                "UPDATE Categorias SET Ativa=0, Data_Atualizacao=? "
                "WHERE ID_Categoria=?",
                (
                    datetime.now().strftime(DATE_FORMAT),
                    category_id,
                ),
            )
        return self.category_by_id(category_id)

    def product_by_barcode(self, barcode):
        barcode = normalize_barcode(barcode)
        if not barcode:
            return None
        return self.connection.execute(
            "SELECT p.ID_Produto, p.Codigo_Barras, p.Descricao, "
            "p.Data_Cadastro, p.Data_Atualizacao, "
            "p.ID_Categoria, c.Nome, c.Cor, c.Ativa "
            "FROM Produtos p INNER JOIN Categorias c "
            "ON c.ID_Categoria=p.ID_Categoria "
            "WHERE p.Codigo_Barras=? COLLATE NOCASE",
            (barcode,),
        ).fetchone()

    def product_by_id(self, product_id):
        return self.connection.execute(
            "SELECT p.ID_Produto, p.Codigo_Barras, p.Descricao, "
            "p.Data_Cadastro, p.Data_Atualizacao, "
            "p.ID_Categoria, c.Nome, c.Cor, c.Ativa "
            "FROM Produtos p INNER JOIN Categorias c "
            "ON c.ID_Categoria=p.ID_Categoria "
            "WHERE p.ID_Produto=?",
            (product_id,),
        ).fetchone()

    def create_product(self, barcode, description, category_id=None):
        barcode = normalize_barcode(barcode)
        description = normalize_product_description(description)
        if not barcode or not description:
            raise ValueError("Código de barras e descrição são obrigatórios.")
        if category_id is None:
            category_id = self.default_category()[0]
        category = self.category_by_id(category_id)
        if not category or not category[4]:
            raise ValueError("Selecione uma categoria ativa.")
        now = datetime.now().strftime(DATE_FORMAT)
        with self.connection:
            self.connection.execute(
                "INSERT INTO Produtos "
                "(Codigo_Barras, Descricao, ID_Categoria, "
                "Data_Cadastro, Data_Atualizacao) "
                "VALUES (?, ?, ?, ?, ?)",
                (barcode, description, category_id, now, now),
            )
        return self.product_by_barcode(barcode)

    def update_product(
        self, product_id, barcode, description, category_id=None
    ):
        barcode = normalize_barcode(barcode)
        description = normalize_product_description(description)
        if not barcode or not description:
            raise ValueError("Código de barras e descrição são obrigatórios.")
        current = self.product_by_id(product_id)
        if not current:
            raise ValueError("O produto selecionado não existe mais.")
        if category_id is None:
            category_id = current[5]
        category = self.category_by_id(category_id)
        if not category or not category[4]:
            raise ValueError("Selecione uma categoria ativa.")
        with self.connection:
            cursor = self.connection.execute(
                "UPDATE Produtos "
                "SET Codigo_Barras=?, Descricao=?, ID_Categoria=?, "
                "Data_Atualizacao=? "
                "WHERE ID_Produto=?",
                (
                    barcode,
                    description,
                    category_id,
                    datetime.now().strftime(DATE_FORMAT),
                    product_id,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError("O produto selecionado não existe mais.")
            self.connection.execute(
                "UPDATE Uso_Interno "
                "SET Codigo_Barras=?, Descricao=?, "
                "ID_Categoria=?, Categoria=? "
                "WHERE ID_Produto=? AND ID_Lista=("
                "SELECT ID_Lista FROM Listas "
                "WHERE Status='Ativa' ORDER BY ID_Lista DESC LIMIT 1"
                ")",
                (
                    barcode,
                    description,
                    category_id,
                    category[1],
                    product_id,
                ),
            )
        return self.product_by_id(product_id)

    def delete_product(self, product_id):
        """Exclui apenas cadastros sem lançamentos, preservando seus vínculos."""
        with self.connection:
            cursor = self.connection.execute(
                "DELETE FROM Produtos WHERE ID_Produto=? "
                "AND NOT EXISTS (SELECT 1 FROM Uso_Interno u "
                "WHERE u.ID_Produto=Produtos.ID_Produto "
                "OR TRIM(u.Codigo_Barras)=Produtos.Codigo_Barras COLLATE NOCASE)",
                (product_id,),
            )
            if cursor.rowcount != 1:
                if not self.product_by_id(product_id):
                    raise ValueError("O produto selecionado não existe mais.")
                raise ValueError(
                    "Este produto possui lançamentos na lista ativa ou no "
                    "histórico e não pode ser excluído. O cadastro e os "
                    "lançamentos foram preservados."
                )

    def products(self, search="", category_id=None):
        clauses = []
        params = []
        if search:
            clauses.append(
                "(p.Codigo_Barras LIKE ? OR p.Descricao LIKE ?)"
            )
            term = f"%{search}%"
            params.extend((term, term))
        if category_id is not None:
            clauses.append("p.ID_Categoria=?")
            params.append(category_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.connection.execute(
            "SELECT p.ID_Produto, p.Codigo_Barras, p.Descricao, "
            "p.ID_Categoria, c.Nome, c.Cor, "
            "COUNT(u.ID_Item), COALESCE(SUM(u.Quantidade), 0), "
            "(SELECT recent.Data_Lancamento FROM Uso_Interno recent "
            " WHERE recent.ID_Produto=p.ID_Produto "
            " ORDER BY recent.ID_Item DESC LIMIT 1) "
            "FROM Produtos p "
            "INNER JOIN Categorias c "
            "ON c.ID_Categoria=p.ID_Categoria "
            "LEFT JOIN Uso_Interno u ON u.ID_Produto=p.ID_Produto "
            f"{where} "
            "GROUP BY p.ID_Produto "
            "ORDER BY p.Descricao COLLATE NOCASE, "
            "p.Codigo_Barras COLLATE NOCASE",
            params,
        ).fetchall()

    def add_item(
        self, list_id, barcode, description, quantity, product_id=None
    ):
        barcode = normalize_barcode(barcode)
        description = normalize_product_description(description)
        default_category = self.default_category()
        category_id, category_name = (
            default_category[0],
            default_category[1],
        )
        if barcode:
            product = (
                self.product_by_id(product_id)
                if product_id is not None
                else self.product_by_barcode(barcode)
            )
            if not product:
                raise ValueError(
                    "O código de barras precisa ser cadastrado "
                    "antes do lançamento."
                )
            product_id, barcode, description = product[:3]
            category_id, category_name = product[5], product[6]
        if product_id is not None:
            existing = self.connection.execute(
                "SELECT ID_Item FROM Uso_Interno "
                "WHERE ID_Lista=? AND ID_Produto=? "
                "ORDER BY ID_Item DESC LIMIT 1",
                (list_id, product_id),
            ).fetchone()
        else:
            existing = self.connection.execute(
                "SELECT ID_Item FROM Uso_Interno "
                "WHERE ID_Lista=? AND ID_Produto IS NULL "
                "AND (Codigo_Barras IS NULL OR LENGTH(TRIM(Codigo_Barras))=0) "
                "AND Descricao=? COLLATE NOCASE "
                "ORDER BY ID_Item DESC LIMIT 1",
                (list_id, description),
            ).fetchone()

        launched = datetime.now().strftime(DATE_FORMAT)
        with self.connection:
            if existing:
                self.connection.execute(
                    "UPDATE Uso_Interno "
                    "SET Quantidade=Quantidade+?, Data_Lancamento=? "
                    "WHERE ID_Item=?",
                    (quantity, launched, existing[0]),
                )
            else:
                self.connection.execute(
                    "INSERT INTO Uso_Interno "
                    "(ID_Lista, Codigo_Barras, Descricao, Categoria, "
                    "Quantidade, Data_Lancamento, ID_Produto, ID_Categoria) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        list_id,
                        barcode or None,
                        description,
                        category_name,
                        quantity,
                        launched,
                        product_id,
                        category_id,
                    ),
                )

    def remove_item(self, item_id):
        cursor = self.connection.execute(
            "DELETE FROM Uso_Interno WHERE ID_Item=? AND ID_Lista=("
            "SELECT ID_Lista FROM Listas WHERE Status='Ativa' LIMIT 1)",
            (item_id,),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def items(self, list_id, search=""):
        params = [list_id]
        where = "WHERE ID_Lista=?"
        if search:
            where += (
                " AND (Codigo_Barras LIKE ? OR Descricao LIKE ? "
                "OR Categoria LIKE ?)"
            )
            term = f"%{search}%"
            params.extend((term, term, term))
        return self.connection.execute(
            "SELECT ID_Item, Codigo_Barras, Descricao, "
            "COALESCE(Categoria, 'Sem categoria'), Quantidade, "
            "Data_Lancamento "
            f"FROM Uso_Interno {where} ORDER BY ID_Item DESC",
            params,
        ).fetchall()

    def close_active_list(self, list_id):
        with self.connection:
            cursor = self.connection.execute(
                "UPDATE Listas SET Status='Fechada', Data_Fechamento=? "
                "WHERE ID_Lista=? AND Status='Ativa'",
                (datetime.now().strftime(DATE_FORMAT), list_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(
                    "A lista ativa foi alterada por outra operação."
                )
            next_number = self.connection.execute(
                "SELECT COALESCE(MAX(Numero_Lista), 0) + 1 FROM Listas"
            ).fetchone()[0]
            self.connection.execute(
                "INSERT INTO Listas "
                "(Numero_Lista, Data_Abertura) VALUES (?, ?)",
                (next_number, datetime.now().strftime(DATE_FORMAT)),
            )

    def history(self, search=""):
        params = []
        clause = "WHERE l.Status='Fechada'"
        if search:
            clause += (
                " AND (CAST(l.Numero_Lista AS TEXT) LIKE ? OR EXISTS ("
                "SELECT 1 FROM Uso_Interno u2 "
                "WHERE u2.ID_Lista=l.ID_Lista "
                "AND (u2.Descricao LIKE ? OR u2.Codigo_Barras LIKE ? "
                "OR u2.Categoria LIKE ?)))"
            )
            term = f"%{search}%"
            params = [term, term, term, term]
        return self.connection.execute(
            "SELECT l.ID_Lista, l.Numero_Lista, l.Data_Abertura, "
            "l.Data_Fechamento, COUNT(u.ID_Item), "
            "COALESCE(SUM(u.Quantidade), 0) "
            "FROM Listas l "
            "LEFT JOIN Uso_Interno u ON u.ID_Lista=l.ID_Lista "
            f"{clause} GROUP BY l.ID_Lista "
            "ORDER BY l.ID_Lista DESC",
            params,
        ).fetchall()

    def stats(self):
        list_id = self.active_list()[0]
        count, quantity = self.connection.execute(
            "SELECT COUNT(*), COALESCE(SUM(Quantidade), 0) "
            "FROM Uso_Interno WHERE ID_Lista=?",
            (list_id,),
        ).fetchone()
        closed = self.connection.execute(
            "SELECT COUNT(*) FROM Listas WHERE Status='Fechada'"
        ).fetchone()[0]
        return count, quantity, closed

    def close(self):
        self.connection.close()


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")


class StatCard(Card):
    def __init__(self, caption, parent=None, compact=False):
        super().__init__(parent)
        self.setProperty("compact", compact)
        if compact:
            self.setFixedHeight(62)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            15, 7 if compact else 15, 15, 7 if compact else 15
        )
        layout.setSpacing(0 if compact else 2)
        self.value_label = QLabel("0")
        self.value_label.setObjectName("statValue")
        self.value_label.setProperty("compact", compact)
        self.caption_label = QLabel(caption.upper())
        self.caption_label.setObjectName("statCaption")
        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)

    def set_value(self, value):
        self.value_label.setText(str(value))


class CategoryEditDialog(QDialog):
    def __init__(self, category=None, parent=None):
        super().__init__(parent)
        editing = category is not None
        self._color = category[3] if editing else "#7C808A"
        self.setWindowTitle(
            "Atualizar categoria" if editing else "Nova categoria"
        )
        self.setModal(True)
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        eyebrow = QLabel("ORGANIZAÇÃO DOS PRODUTOS")
        eyebrow.setObjectName("eyebrow")
        title = QLabel(
            "Editar categoria" if editing else "Criar categoria"
        )
        title.setObjectName("dialogTitle")
        subtitle = QLabel(
            "Use um nome claro, uma breve descrição e uma cor de identificação."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(eyebrow)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        form_card = Card()
        form_layout = QVBoxLayout(form_card)
        form_layout.setContentsMargins(18, 16, 18, 16)
        form_layout.setSpacing(7)

        name_label = QLabel("Nome da categoria")
        name_label.setObjectName("fieldLabel")
        self.name_entry = QLineEdit(category[1] if editing else "")
        self.name_entry.setPlaceholderText("Ex.: Ambulatoriais")
        self.name_entry.setClearButtonEnabled(True)
        description_label = QLabel("Descrição")
        description_label.setObjectName("fieldLabel")
        self.description_entry = QLineEdit(
            category[2] if editing else ""
        )
        self.description_entry.setPlaceholderText(
            "Explique quando esta categoria deve ser utilizada"
        )
        self.description_entry.setClearButtonEnabled(True)
        color_label = QLabel("Cor de identificação")
        color_label.setObjectName("fieldLabel")
        self.color_button = QPushButton("Escolher cor")
        self.color_button.setObjectName("secondaryButton")
        self.color_button.clicked.connect(self._choose_color)
        form_layout.addWidget(name_label)
        form_layout.addWidget(self.name_entry)
        form_layout.addSpacing(5)
        form_layout.addWidget(description_label)
        form_layout.addWidget(self.description_entry)
        form_layout.addSpacing(5)
        form_layout.addWidget(color_label)
        form_layout.addWidget(self.color_button)
        layout.addWidget(form_card)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        save_button = buttons.button(
            QDialogButtonBox.StandardButton.Save
        )
        save_button.setText(
            "Salvar categoria" if editing else "Criar categoria"
        )
        save_button.setObjectName("primaryButton")
        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        cancel_button.setText("Cancelar")
        cancel_button.setObjectName("secondaryButton")
        save_button.clicked.connect(self._validate_and_accept)
        cancel_button.clicked.connect(self.reject)
        layout.addWidget(buttons)

        self.description_entry.returnPressed.connect(
            self._validate_and_accept
        )
        self._update_color_button()
        QTimer.singleShot(0, self.name_entry.setFocus)
        if editing:
            QTimer.singleShot(0, self.name_entry.selectAll)

    def _validate_and_accept(self):
        if not self.name_entry.text().strip():
            QMessageBox.warning(
                self,
                "Nome obrigatório",
                "Informe o nome da categoria.",
            )
            self.name_entry.setFocus()
            return
        self.accept()

    def _choose_color(self):
        chosen = QColorDialog.getColor(
            QColor(self._color), self, "Cor da categoria"
        )
        if chosen.isValid():
            self._color = chosen.name().upper()
            self._update_color_button()

    def _update_color_button(self):
        self.color_button.setText(f"●  {self._color}")
        self.color_button.setStyleSheet(
            f"color: {self._color}; font-weight: 600;"
        )

    def values(self):
        return (
            self.name_entry.text().strip(),
            self.description_entry.text().strip(),
            self._color,
        )


class ProductFormDialog(QDialog):
    def __init__(
        self,
        database,
        product=None,
        barcode="",
        description="",
        parent=None,
    ):
        super().__init__(parent)
        self.database = database
        self.product = product
        editing = product is not None
        self.setWindowTitle(
            "Atualizar produto" if editing else "Cadastrar produto"
        )
        self.setModal(True)
        self.setMinimumWidth(590)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        eyebrow = QLabel(
            "ATUALIZAÇÃO DO CADASTRO"
            if editing
            else "NOVO PRODUTO"
        )
        eyebrow.setObjectName("eyebrow")
        title = QLabel(
            "Editar produto" if editing else "Cadastrar produto"
        )
        title.setObjectName("dialogTitle")
        subtitle = QLabel(
            "Código, descrição e categoria ficam disponíveis "
            "nos próximos lançamentos."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(eyebrow)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        form_card = Card()
        form_layout = QVBoxLayout(form_card)
        form_layout.setContentsMargins(18, 16, 18, 16)
        form_layout.setSpacing(7)

        barcode_label = QLabel("Código de barras")
        barcode_label.setObjectName("fieldLabel")
        self.barcode_entry = QLineEdit(
            product[1] if editing else barcode
        )
        self.barcode_entry.setPlaceholderText(
            "Leia ou digite o código"
        )
        self.barcode_entry.setClearButtonEnabled(True)
        description_label = QLabel("Descrição")
        description_label.setObjectName("fieldLabel")
        self.description_entry = QLineEdit(
            product[2] if editing else description
        )
        self.description_entry.setPlaceholderText(
            "Nome claro para identificar o produto"
        )
        self.description_entry.setClearButtonEnabled(True)
        category_label = QLabel("Categoria")
        category_label.setObjectName("fieldLabel")
        category_row = QHBoxLayout()
        category_row.setSpacing(8)
        self.category_combo = QComboBox()
        self.category_combo.setMinimumHeight(42)
        self.new_category_button = QPushButton("Nova categoria")
        self.new_category_button.setObjectName("secondaryButton")
        self.new_category_button.clicked.connect(
            self._create_category
        )
        category_row.addWidget(self.category_combo, 1)
        category_row.addWidget(self.new_category_button)

        form_layout.addWidget(barcode_label)
        form_layout.addWidget(self.barcode_entry)
        form_layout.addSpacing(5)
        form_layout.addWidget(description_label)
        form_layout.addWidget(self.description_entry)
        form_layout.addSpacing(5)
        form_layout.addWidget(category_label)
        form_layout.addLayout(category_row)
        layout.addWidget(form_card)

        if editing:
            sync_hint = QLabel(
                "Código, descrição e categoria serão sincronizados "
                "na lista ativa. As listas fechadas permanecerão inalteradas."
            )
            sync_hint.setObjectName("dialogHint")
            sync_hint.setWordWrap(True)
            layout.addWidget(sync_hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        save_button = buttons.button(
            QDialogButtonBox.StandardButton.Save
        )
        save_button.setText(
            "Salvar alterações" if editing else "Cadastrar produto"
        )
        save_button.setObjectName("primaryButton")
        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        cancel_button.setText("Cancelar")
        cancel_button.setObjectName("secondaryButton")
        save_button.clicked.connect(self._validate_and_accept)
        cancel_button.clicked.connect(self.reject)
        layout.addWidget(buttons)

        current_category_id = product[5] if editing else None
        self._load_categories(current_category_id)
        self.description_entry.returnPressed.connect(
            self._validate_and_accept
        )
        target = (
            self.description_entry
            if self.barcode_entry.text().strip()
            else self.barcode_entry
        )
        QTimer.singleShot(0, target.setFocus)
        if target.text():
            QTimer.singleShot(0, target.selectAll)

    def _load_categories(self, selected_id=None):
        self.category_combo.clear()
        for category_id, name, color in self.database.active_categories():
            self.category_combo.addItem(f"●  {name}", category_id)
            index = self.category_combo.count() - 1
            self.category_combo.setItemData(
                index, QColor(color), Qt.ItemDataRole.ForegroundRole
            )
            if category_id == selected_id:
                self.category_combo.setCurrentIndex(index)

    def _create_category(self):
        dialog = CategoryEditDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            category = self.database.create_category(*dialog.values())
        except sqlite3.IntegrityError:
            QMessageBox.critical(
                self,
                "Categoria já cadastrada",
                "Já existe uma categoria com esse nome.",
            )
            return
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao cadastrar categoria",
                f"Não foi possível criar a categoria.\n\n{error}",
            )
            return
        self._load_categories(category[0])

    def _validate_and_accept(self):
        if not normalize_barcode(self.barcode_entry.text()):
            QMessageBox.warning(
                self,
                "Código obrigatório",
                "Informe o código de barras do produto.",
            )
            self.barcode_entry.setFocus()
            return
        if not self.description_entry.text().strip():
            QMessageBox.warning(
                self,
                "Descrição obrigatória",
                "Informe a descrição do produto.",
            )
            self.description_entry.setFocus()
            return
        if self.category_combo.currentData() is None:
            QMessageBox.warning(
                self,
                "Categoria obrigatória",
                "Selecione uma categoria para o produto.",
            )
            self.category_combo.setFocus()
            return
        self.accept()

    def values(self):
        return (
            normalize_barcode(self.barcode_entry.text()),
            self.description_entry.text().strip(),
            self.category_combo.currentData(),
        )


class ProductRegistrationDialog(ProductFormDialog):
    def __init__(
        self, database, barcode="", description="", parent=None
    ):
        super().__init__(
            database,
            barcode=barcode,
            description=description,
            parent=parent,
        )


class ProductEditDialog(ProductFormDialog):
    def __init__(self, product, database, parent=None):
        super().__init__(database, product=product, parent=parent)


class App(QMainWindow):
    PALETTES = {
        "dark": {
            "window": "#1B1D20",
            "sidebar": "#242629",
            "card": "#26282C",
            "surface": "#2E3035",
            "surface_hover": "#35383E",
            "header": "#3A3B3E",
            "input": "#222428",
            "border": "#3B3E44",
            "text": "#F4F5F7",
            "muted": "#ADB2BD",
            "muted_strong": "#CDD1D9",
            "danger": "#C96B6B",
        },
        "light": {
            "window": "#F2F1EF",
            "sidebar": "#FAF9F7",
            "card": "#FFFFFF",
            "surface": "#F0EFEC",
            "surface_hover": "#E7E4E0",
            "header": "#E8E5E1",
            "input": "#F7F6F4",
            "border": "#D8D5D1",
            "text": "#242528",
            "muted": "#70747C",
            "muted_strong": "#51555C",
            "danger": "#B34F4F",
        },
    }

    def __init__(self, db_path=DB_PATH, config_path=CONFIG_PATH):
        super().__init__()
        self.config_path = config_path
        self.preferences = self._load_preferences()
        self.theme = self.preferences.get("tema", "dark")
        if self.theme not in self.PALETTES:
            self.theme = "dark"
        self.accent = self.preferences.get("cor_destaque", DEFAULT_ACCENT)
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(self.accent)):
            self.accent = DEFAULT_ACCENT
        self.wallpaper_theme = bool(
            self.preferences.get("tema_papel_parede", False)
        )
        self._wallpaper_signature = None
        self.selected_product_id = None
        self.selected_category_id = None
        self.db = Database(db_path)

        self.setWindowTitle("Controle de Uso Interno")
        if os.path.isfile(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))
        self.setMinimumSize(1040, 680)
        self.resize(1280, 760)
        self._restore_geometry()

        self._build_interface()
        self._create_shortcuts()
        self.apply_theme()
        self.show_page("active")
        self._apply_windows_titlebar()

        self.active_age_timer = QTimer(self)
        self.active_age_timer.setInterval(1000)
        self.active_age_timer.timeout.connect(self._refresh_active_age)
        self.active_age_timer.start()

        self.wallpaper_timer = QTimer(self)
        self.wallpaper_timer.setInterval(15000)
        self.wallpaper_timer.timeout.connect(self._update_wallpaper_theme)
        if self.wallpaper_theme:
            self.wallpaper_timer.start()
            QTimer.singleShot(500, self._update_wallpaper_theme)

    def _load_preferences(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as file:
                data = json.load(file)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_preferences(self):
        geometry = self.normalGeometry()
        self.preferences.update({
            "tema": self.theme,
            "cor_destaque": self.accent,
            "tema_papel_parede": self.wallpaper_theme,
            "geometria_janela": (
                f"{geometry.width()}x{geometry.height()}"
                f"+{geometry.x()}+{geometry.y()}"
            ),
            "janela_maximizada": self.isMaximized(),
        })
        try:
            with open(self.config_path, "w", encoding="utf-8") as file:
                json.dump(
                    self.preferences,
                    file,
                    ensure_ascii=False,
                    indent=2,
                )
        except OSError:
            pass

    def _restore_geometry(self):
        geometry = str(
            self.preferences.get("geometria_janela", "1280x760+70+50")
        )
        match = re.fullmatch(
            r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", geometry
        )
        if match:
            width, height, x, y = map(int, match.groups())
            screen = QApplication.primaryScreen().availableGeometry()
            width = max(1040, min(width, screen.width()))
            height = max(680, min(height, screen.height()))
            if (
                x > screen.right() - 80
                or x + width < screen.left() + 80
                or y > screen.bottom() - 50
                or y + height < screen.top() + 50
            ):
                x = screen.x() + 30
                y = screen.y() + 30
            self.setGeometry(x, y, width, height)
        if self.preferences.get("janela_maximizada", True):
            QTimer.singleShot(0, self.showMaximized)

    def _build_interface(self):
        root = QWidget()
        root.setObjectName("root")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(18)
        self.setCentralWidget(root)

        self.sidebar = self._build_sidebar()
        root_layout.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.stack.setObjectName("pageStack")
        root_layout.addWidget(self.stack, 1)

        self.pages = {
            "active": self._build_active_page(),
            "history": self._build_history_page(),
            "products": self._build_products_page(),
            "categories": self._build_categories_page(),
            "settings": self._build_settings_page(),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

    def _build_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(264)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 20, 18, 18)
        layout.setSpacing(8)

        brand_layout = QHBoxLayout()
        brand_layout.setSpacing(14)
        self.brand_icon = QLabel("UI")
        self.brand_icon.setObjectName("brandIcon")
        self.brand_icon.setFixedSize(50, 50)
        self.brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(3)
        brand_overline = QLabel("CONTROLE DE PRODUTOS")
        brand_overline.setObjectName("brandOverline")
        brand_name = QLabel("Uso interno")
        brand_name.setObjectName("brandName")
        brand_text.addWidget(brand_overline)
        brand_text.addWidget(brand_name)
        brand_layout.addWidget(self.brand_icon)
        brand_layout.addLayout(brand_text, 1)
        layout.addLayout(brand_layout)
        layout.addSpacing(22)

        nav_label = QLabel("NAVEGAÇÃO")
        nav_label.setObjectName("navLabel")
        layout.addWidget(nav_label)

        self.nav_buttons = {}
        entries = (
            ("active", "Lista ativa", "Ctrl+1"),
            ("history", "Histórico", "Ctrl+2"),
            ("products", "Produtos", "Ctrl+3"),
            ("categories", "Categorias", "Ctrl+4"),
            ("settings", "Aparência", "Ctrl+5"),
        )
        for key, text, shortcut in entries:
            button = QPushButton(text)
            button.setProperty("nav", True)
            button.setProperty("active", False)
            button.setToolTip(f"{text}  ·  {shortcut}")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, name=key: self.show_page(name)
            )
            layout.addWidget(button)
            self.nav_buttons[key] = button

        layout.addStretch(1)

        shortcut_card = QFrame()
        shortcut_card.setObjectName("shortcutCard")
        shortcut_layout = QVBoxLayout(shortcut_card)
        shortcut_layout.setContentsMargins(14, 13, 14, 13)
        shortcut_layout.setSpacing(7)
        shortcut_title = QLabel("ATALHOS")
        shortcut_title.setObjectName("shortcutTitle")
        shortcut_text = QLabel(
            "Ctrl+1  lista ativa\n"
            "Ctrl+2  histórico\n"
            "Ctrl+3  produtos\n"
            "Ctrl+4  categorias\n"
            "Ctrl+F  buscar"
        )
        shortcut_text.setObjectName("shortcutText")
        shortcut_layout.addWidget(shortcut_title)
        shortcut_layout.addWidget(shortcut_text)
        layout.addWidget(shortcut_card)

        footer = QLabel("Controle local e seguro")
        footer.setObjectName("sidebarFooter")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(footer)
        return sidebar

    def _page_shell(self, eyebrow, title, subtitle, compact=False):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 2 if compact else 4, 0, 4)
        layout.setSpacing(9 if compact else 14)

        header = QHBoxLayout()
        header.setSpacing(12 if compact else 16)
        titles = QVBoxLayout()
        titles.setSpacing(0 if compact else 2)
        eyebrow_label = QLabel(eyebrow.upper())
        eyebrow_label.setObjectName("eyebrow")
        eyebrow_label.setProperty("compact", compact)
        title_label = QLabel(title)
        title_label.setObjectName("pageTitle")
        title_label.setProperty("compact", compact)
        subtitle_label = QLabel(subtitle)
        subtitle_label.setObjectName("pageSubtitle")
        subtitle_label.setProperty("compact", compact)
        titles.addWidget(eyebrow_label)
        titles.addWidget(title_label)
        titles.addWidget(subtitle_label)
        header.addLayout(titles, 1)
        layout.addLayout(header)
        return page, layout, header

    def _header_badge(
        self, header, value="0", caption="registros", compact=False
    ):
        badge = QFrame()
        badge.setObjectName("headerBadge")
        badge.setProperty("compact", compact)
        badge.setFixedSize(94 if compact else 112, 52 if compact else 68)
        badge_layout = QVBoxLayout(badge)
        badge_layout.setContentsMargins(
            8 if compact else 10,
            5 if compact else 9,
            8 if compact else 10,
            5 if compact else 9,
        )
        badge_layout.setSpacing(0)
        value_label = QLabel(str(value))
        value_label.setObjectName("badgeValue")
        value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        caption_label = QLabel(caption)
        caption_label.setObjectName("badgeCaption")
        caption_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge_layout.addWidget(value_label)
        badge_layout.addWidget(caption_label)
        header.addWidget(badge)
        return value_label, caption_label

    def _section_title(self, title, hint=""):
        wrapper = QWidget()
        layout = QHBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        title_label = QLabel(title)
        title_label.setObjectName("sectionTitle")
        layout.addWidget(title_label)
        layout.addStretch()
        if hint:
            hint_label = QLabel(hint)
            hint_label.setObjectName("sectionHint")
            layout.addWidget(hint_label)
        return wrapper

    def _field(self, label, placeholder="", width=None):
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        caption = QLabel(label)
        caption.setObjectName("fieldLabel")
        entry = QLineEdit()
        entry.setPlaceholderText(placeholder)
        entry.setClearButtonEnabled(True)
        if width:
            entry.setMinimumWidth(width)
        layout.addWidget(caption)
        layout.addWidget(entry)
        return wrapper, entry

    def _build_active_page(self):
        page, layout, header = self._page_shell(
            "MOVIMENTAÇÃO",
            "Lista ativa",
            "Registre os produtos utilizados pela equipe.",
            compact=True,
        )
        self.active_badge, self.active_badge_caption = self._header_badge(
            header, "—", "lista atual", compact=True
        )

        stats_layout = QHBoxLayout()
        stats_layout.setSpacing(8)
        self.stat_launches = StatCard("Lançamentos", compact=True)
        self.stat_quantity = StatCard("Quantidade total", compact=True)
        self.stat_closed = StatCard("Listas fechadas", compact=True)
        self.stat_days_open = StatCard("Dias em aberto", compact=True)
        for card in (
            self.stat_launches,
            self.stat_quantity,
            self.stat_closed,
            self.stat_days_open,
        ):
            stats_layout.addWidget(card, 1)
        layout.addLayout(stats_layout)

        form_card = Card()
        self.active_form_card = form_card
        form_layout = QVBoxLayout(form_card)
        form_layout.setContentsMargins(15, 9, 15, 11)
        form_layout.setSpacing(7)
        form_layout.addWidget(
            self._section_title(
                "Novo lançamento",
                "Leia o código e informe a quantidade",
            )
        )
        fields_layout = QHBoxLayout()
        fields_layout.setSpacing(10)
        barcode_wrap, self.barcode_entry = self._field(
            "Código de barras",
            "Leia ou digite o código",
            210,
        )
        description_wrap, self.description_entry = self._field(
            "Descrição do produto",
            "Preenchida automaticamente pelo cadastro",
            330,
        )
        quantity_wrap, self.quantity_entry = self._field(
            "Quantidade",
            "Ex.: 1 ou 0,5",
            130,
        )
        self.add_button = QPushButton("Adicionar à lista  →")
        self.add_button.setObjectName("primaryButton")
        self.add_button.setProperty("compact", True)
        self.add_button.setMinimumWidth(180)
        self.add_button.setFixedHeight(38)
        for entry in (
            self.barcode_entry,
            self.description_entry,
            self.quantity_entry,
        ):
            entry.setProperty("compact", True)
        fields_layout.addWidget(barcode_wrap, 2)
        fields_layout.addWidget(description_wrap, 4)
        fields_layout.addWidget(quantity_wrap, 1)
        fields_layout.addWidget(
            self.add_button, 0, Qt.AlignmentFlag.AlignBottom
        )
        form_layout.addLayout(fields_layout)
        layout.addWidget(form_card)

        table_card = Card()
        self.active_table_card = table_card
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(15, 10, 15, 11)
        table_layout.setSpacing(8)
        table_toolbar = QHBoxLayout()
        table_toolbar.addWidget(
            self._section_title("Produtos desta lista")
        )
        self.active_search = QLineEdit()
        self.active_search.setPlaceholderText(
            "Buscar por código ou descrição"
        )
        self.active_search.setClearButtonEnabled(True)
        self.active_search.setMaximumWidth(330)
        self.active_search.setProperty("compact", True)
        self.remove_button = QPushButton("Remover selecionado")
        self.remove_button.setObjectName("secondaryButton")
        self.remove_button.setProperty("compact", True)
        self.close_list_button = QPushButton("Realizar baixa")
        self.close_list_button.setObjectName("dangerButton")
        self.close_list_button.setProperty("compact", True)
        self.close_list_button.setMinimumWidth(145)
        table_toolbar.addStretch()
        table_toolbar.addWidget(self.active_search)
        table_toolbar.addWidget(self.remove_button)
        table_toolbar.addWidget(self.close_list_button)
        table_layout.addLayout(table_toolbar)
        self.active_table = self._create_table(
            (
                "Código de barras",
                "Descrição",
                "Categoria",
                "Quantidade",
                "Lançado em",
            ),
            (175, 350, 170, 100, 155),
            stretch_column=1,
        )
        self.active_table.verticalHeader().setDefaultSectionSize(38)
        table_layout.addWidget(self.active_table, 1)

        self.active_status = QLabel("")
        self.active_status.setObjectName("sectionHint")
        table_layout.addWidget(self.active_status)
        layout.addWidget(table_card, 1)

        self.barcode_entry.returnPressed.connect(self._barcode_entered)
        self.description_entry.returnPressed.connect(
            self.quantity_entry.setFocus
        )
        self.quantity_entry.returnPressed.connect(self._add_item)
        self.add_button.clicked.connect(self._add_item)
        self.active_search.textChanged.connect(self.refresh_active)
        self.remove_button.clicked.connect(self._remove_item)
        self.close_list_button.clicked.connect(self._close_list)
        return page

    def _build_history_page(self):
        page, layout, header = self._page_shell(
            "CONSULTA",
            "Histórico",
            "Revise as listas encerradas e cada produto movimentado.",
        )
        self.history_badge, _caption = self._header_badge(
            header, "0", "listas fechadas"
        )

        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText(
            "Buscar por número da lista, código ou descrição"
        )
        self.history_search.setClearButtonEnabled(True)
        layout.addWidget(self.history_search)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        left_card = Card()
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(16, 15, 16, 16)
        left_layout.setSpacing(10)
        left_layout.addWidget(
            self._section_title("Listas fechadas", "Selecione uma linha")
        )
        self.history_table = self._create_table(
            ("Lista", "Abertura", "Fechamento", "Itens"),
            (70, 145, 145, 65),
            stretch_column=2,
        )
        left_layout.addWidget(self.history_table)

        right_card = Card()
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(16, 15, 16, 16)
        right_layout.setSpacing(10)
        self.history_detail_title = self._section_title(
            "Detalhes da lista",
            "Selecione uma lista à esquerda",
        )
        right_layout.addWidget(self.history_detail_title)
        self.detail_table = self._create_table(
            ("Código", "Descrição", "Categoria", "Qtd.", "Horário"),
            (135, 260, 150, 65, 135),
            stretch_column=1,
        )
        right_layout.addWidget(self.detail_table)
        splitter.addWidget(left_card)
        splitter.addWidget(right_card)
        splitter.setSizes([460, 650])
        layout.addWidget(splitter, 1)

        self.history_search.textChanged.connect(self.refresh_history)
        self.history_table.itemSelectionChanged.connect(
            self._select_history
        )
        return page

    def _build_products_page(self):
        page, layout, header = self._page_shell(
            "CADASTRO",
            "Produtos",
            "Cadastre, classifique e ajuste os produtos utilizados.",
        )
        self.products_badge, _caption = self._header_badge(
            header, "0", "produtos"
        )

        action_card = Card()
        action_layout = QHBoxLayout(action_card)
        action_layout.setContentsMargins(18, 14, 18, 14)
        action_layout.setSpacing(14)
        action_text = QVBoxLayout()
        action_text.setSpacing(3)
        action_title = QLabel("Cadastro rápido e organizado")
        action_title.setObjectName("sectionTitle")
        action_hint = QLabel(
            "Informe código, descrição e categoria em uma única janela."
        )
        action_hint.setObjectName("sectionHint")
        action_text.addWidget(action_title)
        action_text.addWidget(action_hint)
        self.new_product_button = QPushButton("Cadastrar novo produto  →")
        self.new_product_button.setObjectName("primaryButton")
        self.new_product_button.setMinimumWidth(215)
        action_layout.addLayout(action_text, 1)
        action_layout.addWidget(self.new_product_button)
        layout.addWidget(action_card)

        table_card = Card()
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(18, 15, 18, 16)
        table_layout.setSpacing(12)
        toolbar = QHBoxLayout()
        toolbar.addWidget(
            self._section_title("Cadastro completo")
        )
        self.product_category_filter = QComboBox()
        self.product_category_filter.setMinimumHeight(42)
        self.product_category_filter.setMaximumWidth(240)
        self.product_search = QLineEdit()
        self.product_search.setPlaceholderText(
            "Buscar código ou descrição"
        )
        self.product_search.setClearButtonEnabled(True)
        self.product_search.setMaximumWidth(310)
        toolbar.addStretch()
        toolbar.addWidget(self.product_category_filter)
        toolbar.addWidget(self.product_search)
        table_layout.addLayout(toolbar)
        self.products_table = self._create_table(
            (
                "Código de barras",
                "Descrição",
                "Categoria",
                "Lançamentos",
                "Qtd. total",
                "Último uso",
            ),
            (175, 330, 175, 95, 85, 150),
            stretch_column=1,
        )
        self.products_table.setToolTip(
            "Duplo clique ou pressione Enter para atualizar o produto."
        )
        self.products_table.horizontalHeader().setMinimumSectionSize(140)
        table_layout.addWidget(self.products_table)
        product_actions = QHBoxLayout()
        product_actions.addStretch()
        self.delete_product_button = QPushButton("Excluir produto")
        self.delete_product_button.setObjectName("dangerButton")
        self.delete_product_button.setEnabled(False)
        self.delete_product_button.setToolTip(
            "Exclui o cadastro selecionado após confirmação. "
            "Produtos com lançamentos são preservados."
        )
        product_actions.addWidget(self.delete_product_button)
        table_layout.addLayout(product_actions)
        layout.addWidget(table_card, 1)

        self.product_search.textChanged.connect(self.refresh_products)
        self.product_category_filter.currentIndexChanged.connect(
            self.refresh_products
        )
        self.products_table.itemSelectionChanged.connect(
            self._select_product
        )
        self.products_table.cellDoubleClicked.connect(
            self._open_product_edit_dialog
        )
        self.new_product_button.clicked.connect(
            self._open_new_product_dialog
        )
        self.delete_product_button.clicked.connect(self._delete_product)
        self._reload_product_category_filter()
        return page

    def _build_categories_page(self):
        page, layout, header = self._page_shell(
            "ORGANIZAÇÃO",
            "Categorias",
            "Organize os produtos por finalidade e mantenha o cadastro claro.",
        )
        self.categories_badge, _caption = self._header_badge(
            header, "0", "ativas"
        )

        action_card = Card()
        action_layout = QHBoxLayout(action_card)
        action_layout.setContentsMargins(18, 14, 18, 14)
        action_text = QVBoxLayout()
        action_text.setSpacing(3)
        action_title = QLabel("Estrutura de categorias")
        action_title.setObjectName("sectionTitle")
        action_hint = QLabel(
            "Edite por duplo clique e desative sem apagar o histórico."
        )
        action_hint.setObjectName("sectionHint")
        action_text.addWidget(action_title)
        action_text.addWidget(action_hint)
        self.new_category_button = QPushButton("Nova categoria  →")
        self.new_category_button.setObjectName("primaryButton")
        self.new_category_button.setMinimumWidth(175)
        action_layout.addLayout(action_text, 1)
        action_layout.addWidget(self.new_category_button)
        layout.addWidget(action_card)

        table_card = Card()
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(18, 15, 18, 16)
        table_layout.setSpacing(12)
        toolbar = QHBoxLayout()
        toolbar.addWidget(
            self._section_title("Categorias cadastradas")
        )
        self.category_search = QLineEdit()
        self.category_search.setPlaceholderText(
            "Buscar categoria ou descrição"
        )
        self.category_search.setClearButtonEnabled(True)
        self.category_search.setMaximumWidth(310)
        self.category_status_filter = QComboBox()
        self.category_status_filter.setMinimumHeight(42)
        self.category_status_filter.addItem("Todas", True)
        self.category_status_filter.addItem("Somente ativas", False)
        self.category_toggle_button = QPushButton("Desativar")
        self.category_toggle_button.setObjectName("secondaryButton")
        toolbar.addStretch()
        toolbar.addWidget(self.category_status_filter)
        toolbar.addWidget(self.category_search)
        toolbar.addWidget(self.category_toggle_button)
        table_layout.addLayout(toolbar)

        self.categories_table = self._create_table(
            ("Categoria", "Descrição", "Produtos", "Status"),
            (220, 520, 95, 110),
            stretch_column=1,
        )
        self.categories_table.setToolTip(
            "Duplo clique ou pressione Enter para editar a categoria."
        )
        table_layout.addWidget(self.categories_table)
        layout.addWidget(table_card, 1)

        self.new_category_button.clicked.connect(
            self._open_new_category_dialog
        )
        self.category_search.textChanged.connect(
            self.refresh_categories
        )
        self.category_status_filter.currentIndexChanged.connect(
            self.refresh_categories
        )
        self.categories_table.itemSelectionChanged.connect(
            self._select_category
        )
        self.categories_table.cellDoubleClicked.connect(
            self._open_category_edit_dialog
        )
        self.category_toggle_button.clicked.connect(
            self._toggle_selected_category
        )
        return page

    def _build_settings_page(self):
        page, layout, header = self._page_shell(
            "PREFERÊNCIAS",
            "Aparência",
            "Ajuste a interface sem alterar seus dados operacionais.",
        )
        self.settings_badge, _caption = self._header_badge(
            header,
            "Qt",
            "PySide6",
        )

        theme_card = Card()
        theme_layout = QGridLayout(theme_card)
        theme_layout.setContentsMargins(20, 18, 20, 18)
        theme_layout.setHorizontalSpacing(18)
        theme_layout.setVerticalSpacing(8)
        theme_title = QLabel("Tema da interface")
        theme_title.setObjectName("sectionTitle")
        theme_hint = QLabel(
            "Escolha a leitura visual mais confortável para o ambiente."
        )
        theme_hint.setObjectName("sectionHint")
        self.dark_button = QPushButton("Usar tema escuro")
        self.dark_button.setObjectName("primaryButton")
        self.light_button = QPushButton("Usar tema claro")
        self.light_button.setObjectName("secondaryButton")
        theme_layout.addWidget(theme_title, 0, 0)
        theme_layout.addWidget(theme_hint, 1, 0)
        theme_layout.addWidget(self.dark_button, 0, 1, 2, 1)
        theme_layout.addWidget(self.light_button, 0, 2, 2, 1)
        layout.addWidget(theme_card)

        accent_card = Card()
        accent_layout = QGridLayout(accent_card)
        accent_layout.setContentsMargins(20, 18, 20, 18)
        accent_layout.setHorizontalSpacing(18)
        accent_layout.setVerticalSpacing(8)
        accent_title = QLabel("Cor de destaque")
        accent_title.setObjectName("sectionTitle")
        accent_hint = QLabel(
            "Aplicada à navegação, seleções e ações principais."
        )
        accent_hint.setObjectName("sectionHint")
        self.accent_preview = QFrame()
        self.accent_preview.setObjectName("accentPreview")
        self.accent_preview.setFixedSize(52, 42)
        self.accent_button = QPushButton("Escolher cor")
        self.accent_button.setObjectName("secondaryButton")
        accent_layout.addWidget(accent_title, 0, 0)
        accent_layout.addWidget(accent_hint, 1, 0)
        accent_layout.addWidget(self.accent_preview, 0, 1, 2, 1)
        accent_layout.addWidget(self.accent_button, 0, 2, 2, 1)
        layout.addWidget(accent_card)

        wallpaper_card = Card()
        wallpaper_layout = QHBoxLayout(wallpaper_card)
        wallpaper_layout.setContentsMargins(20, 18, 20, 18)
        wallpaper_text = QVBoxLayout()
        wallpaper_title = QLabel("Ajustar pelo papel de parede")
        wallpaper_title.setObjectName("sectionTitle")
        wallpaper_hint = QLabel(
            "Atualiza automaticamente tema e destaque usando o wallpaper."
        )
        wallpaper_hint.setObjectName("sectionHint")
        wallpaper_text.addWidget(wallpaper_title)
        wallpaper_text.addWidget(wallpaper_hint)
        self.wallpaper_check = QCheckBox("Ativado")
        self.wallpaper_check.setChecked(self.wallpaper_theme)
        self.wallpaper_check.setEnabled(Image is not None)
        wallpaper_layout.addLayout(wallpaper_text, 1)
        wallpaper_layout.addWidget(self.wallpaper_check)
        layout.addWidget(wallpaper_card)
        layout.addItem(
            QSpacerItem(
                10,
                10,
                QSizePolicy.Policy.Minimum,
                QSizePolicy.Policy.Expanding,
            )
        )

        self.dark_button.clicked.connect(
            lambda: self._set_theme("dark")
        )
        self.light_button.clicked.connect(
            lambda: self._set_theme("light")
        )
        self.accent_button.clicked.connect(self._choose_accent)
        self.wallpaper_check.toggled.connect(
            self._toggle_wallpaper_theme
        )
        return page

    def _create_table(self, headers, widths, stretch_column=None):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(40)
        table.horizontalHeader().setMinimumHeight(38)
        for column, width in enumerate(widths):
            table.setColumnWidth(column, width)
            table.horizontalHeader().setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.Interactive,
            )
        if stretch_column is not None:
            table.horizontalHeader().setSectionResizeMode(
                stretch_column,
                QHeaderView.ResizeMode.Stretch,
            )
        table.installEventFilter(self)
        return table

    def _create_shortcuts(self):
        shortcuts = (
            ("Ctrl+1", lambda: self.show_page("active")),
            ("Ctrl+2", lambda: self.show_page("history")),
            ("Ctrl+3", lambda: self.show_page("products")),
            ("Ctrl+4", lambda: self.show_page("categories")),
            ("Ctrl+5", lambda: self.show_page("settings")),
            ("Ctrl+F", self._focus_current_search),
            ("F11", self._toggle_fullscreen),
        )
        self.shortcut_actions = []
        for sequence, callback in shortcuts:
            action = QAction(self)
            action.setShortcut(QKeySequence(sequence))
            action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
            action.triggered.connect(callback)
            self.addAction(action)
            self.shortcut_actions.append(action)

    def eventFilter(self, watched, event):
        if (
            isinstance(watched, QTableWidget)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        ):
            if watched is self.products_table:
                self._open_product_edit_dialog()
                return True
            if watched is self.categories_table:
                self._open_category_edit_dialog()
                return True
            if watched is self.history_table:
                self._select_history()
                return True
        return super().eventFilter(watched, event)

    def _focus_current_search(self):
        targets = {
            "active": self.active_search,
            "history": self.history_search,
            "products": self.product_search,
            "categories": self.category_search,
        }
        target = targets.get(self.current_page)
        if target:
            target.setFocus()
            target.selectAll()

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def show_page(self, name):
        self.current_page = name
        self.stack.setCurrentWidget(self.pages[name])
        for key, button in self.nav_buttons.items():
            button.setProperty("active", key == name)
            button.style().unpolish(button)
            button.style().polish(button)
        if name == "active":
            self.refresh_active()
            QTimer.singleShot(0, self.barcode_entry.setFocus)
        elif name == "history":
            self.refresh_history()
            QTimer.singleShot(0, self.history_table.setFocus)
        elif name == "products":
            self.refresh_products()
            QTimer.singleShot(0, self.products_table.setFocus)
        elif name == "categories":
            self.refresh_categories()
            QTimer.singleShot(0, self.categories_table.setFocus)

    @staticmethod
    def _set_table_item(
        table, row, column, value, alignment=None, row_id=None
    ):
        item = QTableWidgetItem(str(value))
        if alignment is not None:
            item.setTextAlignment(alignment)
        if row_id is not None:
            item.setData(Qt.ItemDataRole.UserRole, row_id)
        table.setItem(row, column, item)
        return item

    def _add_barcode_copy_button(self, table, row, barcode):
        container = QWidget()
        container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout = QHBoxLayout(container)
        layout.setContentsMargins(5, 2, 5, 2)
        layout.setSpacing(0)
        layout.addStretch()

        button = MonochromeToolButton('copy', container)
        button.setObjectName("copyBarcodeButton")
        button.setFixedSize(27, 27)
        button.setToolTip(f"Copiar código de barras {barcode}")
        button.setAccessibleName(f"Copiar código de barras {barcode}")
        button.clicked.connect(
            lambda _checked=False, value=barcode, source=button:
            self._copy_barcode(value, source)
        )
        layout.addWidget(button)
        table.setCellWidget(row, 0, container)

    @staticmethod
    def _copy_barcode(barcode, source=None):
        QApplication.clipboard().setText(barcode)
        if source is not None:
            QToolTip.showText(
                source.mapToGlobal(source.rect().bottomLeft()),
                "Código de barras copiado.",
                source,
            )

    def _refresh_active_age(self):
        today = datetime.now().date()
        if getattr(self, "_active_age_date", None) == today:
            return
        self._active_age_date = today
        try:
            opened_date = datetime.strptime(self._active_opened, DATE_FORMAT).date()
        except (ValueError, TypeError):
            self.stat_days_open.set_value("—")
            self.stat_days_open.setToolTip("Data de abertura inválida.")
            return
        days = max(0, (today - opened_date).days)
        self.stat_days_open.set_value(days)
        self.stat_days_open.setToolTip(
            f"Aberta em {self._active_opened}. Contagem por dias corridos; "
            "o dia da abertura corresponde a 0."
        )

    def refresh_active(self):
        active = self.db.active_list()
        list_id, number, opened = active
        self._active_opened = opened
        self._active_age_date = None
        self._refresh_active_age()
        self.active_badge.setText(str(number))
        self.active_status.setText(f"Lista {number}  ·  aberta em {opened}")
        rows = self.db.items(list_id, self.active_search.text().strip())
        self.active_table.setRowCount(len(rows))
        center = Qt.AlignmentFlag.AlignCenter
        for row_index, (
            item_id,
            barcode,
            description,
            category,
            quantity,
            launched,
        ) in enumerate(rows):
            self._set_table_item(
                self.active_table,
                row_index,
                0,
                barcode or "—",
                (
                    Qt.AlignmentFlag.AlignVCenter
                    | Qt.AlignmentFlag.AlignLeft
                    if barcode
                    else center
                ),
                item_id,
            )
            if barcode:
                self._add_barcode_copy_button(
                    self.active_table, row_index, barcode
                )
            self._set_table_item(
                self.active_table, row_index, 1, description
            )
            self._set_table_item(
                self.active_table,
                row_index,
                2,
                category,
                center,
            )
            self._set_table_item(
                self.active_table,
                row_index,
                3,
                display_quantity(quantity),
                center,
            )
            self._set_table_item(
                self.active_table, row_index, 4, launched, center
            )
        count, total, closed = self.db.stats()
        self.stat_launches.set_value(count)
        self.stat_quantity.set_value(display_quantity(total))
        self.stat_closed.set_value(closed)

    def refresh_history(self):
        rows = self.db.history(self.history_search.text().strip())
        self.history_table.blockSignals(True)
        self.history_table.setRowCount(len(rows))
        center = Qt.AlignmentFlag.AlignCenter
        for row_index, (
            list_id,
            number,
            opened,
            closed,
            count,
            _total,
        ) in enumerate(rows):
            self._set_table_item(
                self.history_table,
                row_index,
                0,
                number,
                center,
                list_id,
            )
            self._set_table_item(
                self.history_table, row_index, 1, opened, center
            )
            self._set_table_item(
                self.history_table,
                row_index,
                2,
                closed or "—",
                center,
            )
            self._set_table_item(
                self.history_table, row_index, 3, count, center
            )
        self.history_table.blockSignals(False)
        self.detail_table.setRowCount(0)
        closed_count = self.db.stats()[2]
        self.history_badge.setText(str(closed_count))

    def _select_history(self):
        row = self.history_table.currentRow()
        if row < 0:
            return
        first_item = self.history_table.item(row, 0)
        if first_item is None:
            return
        list_id = first_item.data(Qt.ItemDataRole.UserRole)
        items = self.db.items(list_id)
        self.detail_table.setRowCount(len(items))
        center = Qt.AlignmentFlag.AlignCenter
        for row_index, (
            _item_id,
            barcode,
            description,
            category,
            quantity,
            launched,
        ) in enumerate(items):
            self._set_table_item(
                self.detail_table,
                row_index,
                0,
                barcode or "—",
                center,
            )
            self._set_table_item(
                self.detail_table, row_index, 1, description
            )
            self._set_table_item(
                self.detail_table,
                row_index,
                2,
                category,
                center,
            )
            self._set_table_item(
                self.detail_table,
                row_index,
                3,
                display_quantity(quantity),
                center,
            )
            self._set_table_item(
                self.detail_table, row_index, 4, launched, center
            )

    def refresh_products(self):
        category_id = self.product_category_filter.currentData()
        rows = self.db.products(
            self.product_search.text().strip(), category_id
        )
        selected_id = self.selected_product_id
        self.products_table.blockSignals(True)
        self.products_table.clearSelection()
        self.products_table.setCurrentCell(-1, -1)
        self.products_table.setRowCount(len(rows))
        center = Qt.AlignmentFlag.AlignCenter
        selected_row = -1
        for row_index, (
            product_id,
            barcode,
            description,
            _category_id,
            category_name,
            category_color,
            movements,
            quantity,
            latest,
        ) in enumerate(rows):
            self._set_table_item(
                self.products_table,
                row_index,
                0,
                barcode,
                Qt.AlignmentFlag.AlignVCenter
                | Qt.AlignmentFlag.AlignLeft,
                product_id,
            )
            self._add_barcode_copy_button(
                self.products_table, row_index, barcode
            )
            self._set_table_item(
                self.products_table, row_index, 1, description
            )
            self._set_table_item(
                self.products_table,
                row_index,
                2,
                f"●  {category_name}",
                None,
            ).setForeground(QColor(category_color))
            self._set_table_item(
                self.products_table,
                row_index,
                3,
                movements,
                center,
            )
            self._set_table_item(
                self.products_table,
                row_index,
                4,
                display_quantity(quantity),
                center,
            )
            self._set_table_item(
                self.products_table,
                row_index,
                5,
                latest or "—",
                center,
            )
            if product_id == selected_id:
                selected_row = row_index
        self.products_table.blockSignals(False)
        self.products_badge.setText(str(len(self.db.products())))
        if selected_row >= 0:
            self.products_table.selectRow(selected_row)
            self.products_table.scrollToItem(
                self.products_table.item(selected_row, 0)
            )
        self._select_product()

    def _select_product(self):
        self.selected_product_id = None
        self.delete_product_button.setEnabled(False)
        row = self.products_table.currentRow()
        if row < 0 or not self.products_table.selectionModel().hasSelection():
            return
        first_item = self.products_table.item(row, 0)
        if first_item is None:
            return
        product_id = first_item.data(Qt.ItemDataRole.UserRole)
        product = self.db.product_by_id(product_id)
        if not product:
            self.refresh_products()
            return
        self.selected_product_id = product[0]
        self.delete_product_button.setEnabled(True)

    def _delete_product(self):
        self._select_product()
        if self.selected_product_id is None:
            return
        product = self.db.product_by_id(self.selected_product_id)
        if not product:
            self.refresh_products()
            return
        if QMessageBox.question(
            self,
            "Excluir produto",
            f"Deseja excluir o cadastro de {product[2]}?\n"
            f"Código de barras: {product[1]}\n\n"
            "A exclusão só será permitida se não houver lançamentos "
            "vinculados ao produto.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.db.delete_product(product[0])
        except ValueError as error:
            QMessageBox.warning(self, "Produto não excluído", str(error))
            self.refresh_products()
            return
        except sqlite3.Error as error:
            QMessageBox.critical(self, "Erro ao excluir produto", str(error))
            return
        self.selected_product_id = None
        self.refresh_products()
        self.refresh_categories()
        QMessageBox.information(self, "Produto excluído", "Cadastro excluído com sucesso.")

    def _reload_product_category_filter(self, selected_id=None):
        if selected_id is None:
            selected_id = self.product_category_filter.currentData()
        self.product_category_filter.blockSignals(True)
        self.product_category_filter.clear()
        self.product_category_filter.addItem("Todas as categorias", None)
        selected_index = 0
        for category_id, name, color in self.db.active_categories():
            self.product_category_filter.addItem(
                f"●  {name}", category_id
            )
            index = self.product_category_filter.count() - 1
            self.product_category_filter.setItemData(
                index, QColor(color), Qt.ItemDataRole.ForegroundRole
            )
            if category_id == selected_id:
                selected_index = index
        self.product_category_filter.setCurrentIndex(selected_index)
        self.product_category_filter.blockSignals(False)

    def _open_new_product_dialog(self):
        dialog = ProductRegistrationDialog(self.db, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            product = self.db.create_product(*dialog.values())
        except sqlite3.IntegrityError:
            QMessageBox.critical(
                self,
                "Código já cadastrado",
                "Já existe um produto com esse código de barras.",
            )
            return
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao salvar cadastro",
                f"Não foi possível cadastrar o produto.\n\n{error}",
            )
            return
        self.selected_product_id = product[0]
        self._reload_product_category_filter(product[5])
        self.refresh_products()
        self.refresh_categories()
        QMessageBox.information(
            self, "Cadastro salvo", "Produto cadastrado com sucesso."
        )

    def _open_product_edit_dialog(self, *_args):
        row = self.products_table.currentRow()
        if row < 0:
            return
        first_item = self.products_table.item(row, 0)
        if first_item is None:
            return
        product_id = first_item.data(Qt.ItemDataRole.UserRole)
        product = self.db.product_by_id(product_id)
        if not product:
            self.refresh_products()
            return
        dialog = ProductEditDialog(product, self.db, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        barcode, description, category_id = dialog.values()
        try:
            updated = self.db.update_product(
                product_id, barcode, description, category_id
            )
        except sqlite3.IntegrityError:
            QMessageBox.critical(
                self,
                "Código já cadastrado",
                "Já existe um produto com esse código de barras.",
            )
            return
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao atualizar cadastro",
                f"Não foi possível atualizar o produto.\n\n{error}",
            )
            return
        self.selected_product_id = updated[0]
        self._reload_product_category_filter(updated[5])
        self.refresh_products()
        self.refresh_active()
        self.refresh_categories()
        QMessageBox.information(
            self,
            "Cadastro atualizado",
            "Produto atualizado e lista ativa sincronizada.",
        )

    def refresh_categories(self):
        include_inactive = bool(
            self.category_status_filter.currentData()
        )
        rows = self.db.categories(
            self.category_search.text().strip(), include_inactive
        )
        selected_id = self.selected_category_id
        self.categories_table.blockSignals(True)
        self.categories_table.setRowCount(len(rows))
        center = Qt.AlignmentFlag.AlignCenter
        selected_row = -1
        for row_index, (
            category_id,
            name,
            description,
            color,
            active,
            _system,
            product_count,
        ) in enumerate(rows):
            category_item = self._set_table_item(
                self.categories_table,
                row_index,
                0,
                f"●  {name}",
                None,
                category_id,
            )
            category_item.setForeground(QColor(color))
            self._set_table_item(
                self.categories_table,
                row_index,
                1,
                description or "—",
            )
            self._set_table_item(
                self.categories_table,
                row_index,
                2,
                product_count,
                center,
            )
            self._set_table_item(
                self.categories_table,
                row_index,
                3,
                "Ativa" if active else "Inativa",
                center,
            )
            if category_id == selected_id:
                selected_row = row_index
        self.categories_table.blockSignals(False)
        active_count = len(self.db.categories(include_inactive=False))
        self.categories_badge.setText(str(active_count))
        if selected_row >= 0:
            self.categories_table.selectRow(selected_row)
            self.categories_table.scrollToItem(
                self.categories_table.item(selected_row, 0)
            )
        elif not self.categories_table.selectionModel().hasSelection():
            self.category_toggle_button.setEnabled(False)

    def _select_category(self):
        row = self.categories_table.currentRow()
        if row < 0:
            self.selected_category_id = None
            self.category_toggle_button.setEnabled(False)
            return
        item = self.categories_table.item(row, 0)
        if item is None:
            return
        category = self.db.category_by_id(
            item.data(Qt.ItemDataRole.UserRole)
        )
        if not category:
            self.refresh_categories()
            return
        self.selected_category_id = category[0]
        self.category_toggle_button.setText(
            "Desativar" if category[4] else "Reativar"
        )
        self.category_toggle_button.setEnabled(
            not (category[4] and category[5])
        )
        self.category_toggle_button.setToolTip(
            "A categoria padrão não pode ser desativada."
            if category[4] and category[5]
            else ""
        )

    def _open_new_category_dialog(self):
        dialog = CategoryEditDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            category = self.db.create_category(*dialog.values())
        except sqlite3.IntegrityError:
            QMessageBox.critical(
                self,
                "Categoria já cadastrada",
                "Já existe uma categoria com esse nome.",
            )
            return
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao cadastrar categoria",
                f"Não foi possível criar a categoria.\n\n{error}",
            )
            return
        self.selected_category_id = category[0]
        self._reload_product_category_filter()
        self.refresh_categories()
        QMessageBox.information(
            self, "Categoria criada", "Categoria cadastrada com sucesso."
        )

    def _open_category_edit_dialog(self, *_args):
        row = self.categories_table.currentRow()
        if row < 0:
            return
        item = self.categories_table.item(row, 0)
        if item is None:
            return
        category_id = item.data(Qt.ItemDataRole.UserRole)
        category = self.db.category_by_id(category_id)
        if not category:
            self.refresh_categories()
            return
        dialog = CategoryEditDialog(category, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            updated = self.db.update_category(
                category_id, *dialog.values()
            )
        except sqlite3.IntegrityError:
            QMessageBox.critical(
                self,
                "Categoria já cadastrada",
                "Já existe uma categoria com esse nome.",
            )
            return
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao atualizar categoria",
                f"Não foi possível atualizar a categoria.\n\n{error}",
            )
            return
        self.selected_category_id = updated[0]
        self._reload_product_category_filter()
        self.refresh_categories()
        self.refresh_products()
        self.refresh_active()
        QMessageBox.information(
            self,
            "Categoria atualizada",
            "Categoria atualizada e lista ativa sincronizada.",
        )

    def _toggle_selected_category(self):
        category = self.db.category_by_id(self.selected_category_id)
        if not category:
            return
        replacement_id = None
        if category[4]:
            product_count = self.db.connection.execute(
                "SELECT COUNT(*) FROM Produtos WHERE ID_Categoria=?",
                (category[0],),
            ).fetchone()[0]
            if product_count:
                replacements = [
                    row for row in self.db.active_categories()
                    if row[0] != category[0]
                ]
                if not replacements:
                    QMessageBox.warning(
                        self,
                        "Sem categoria de destino",
                        "Crie outra categoria ativa antes de desativar esta.",
                    )
                    return
                labels = [row[1] for row in replacements]
                selected, accepted = QInputDialog.getItem(
                    self,
                    "Mover produtos",
                    f"Escolha a categoria que receberá "
                    f"{product_count} produto(s):",
                    labels,
                    0,
                    False,
                )
                if not accepted:
                    return
                replacement_id = next(
                    row[0] for row in replacements if row[1] == selected
                )
            question = (
                f"Desativar a categoria “{category[1]}”?"
                if not product_count
                else f"Desativar “{category[1]}” e mover "
                     f"{product_count} produto(s)?"
            )
        else:
            question = f"Reativar a categoria “{category[1]}”?"
        if (
            QMessageBox.question(
                self, "Confirmar alteração", question
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            self.db.set_category_active(
                category[0], not category[4], replacement_id
            )
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao alterar categoria",
                f"Não foi possível concluir a alteração.\n\n{error}",
            )
            return
        self._reload_product_category_filter()
        self.refresh_categories()
        self.refresh_products()
        self.refresh_active()

    def _get_or_register_product(self, barcode, description_hint=""):
        barcode = normalize_barcode(barcode)
        product = self.db.product_by_barcode(barcode)
        if product:
            return product
        dialog = ProductRegistrationDialog(
            self.db,
            barcode=barcode,
            description=str(description_hint or "").strip(),
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        try:
            product = self.db.create_product(*dialog.values())
        except sqlite3.IntegrityError:
            existing = self.db.product_by_barcode(barcode)
            if existing:
                return existing
            QMessageBox.critical(
                self,
                "Código já cadastrado",
                "O código foi cadastrado por outra operação. "
                "Tente novamente.",
            )
            return None
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao cadastrar",
                f"Não foi possível cadastrar o produto.\n\n{error}",
            )
            return None
        self._reload_product_category_filter(product[5])
        self.refresh_products()
        self.refresh_categories()
        return product

    def _barcode_entered(self):
        barcode = normalize_barcode(self.barcode_entry.text())
        if not barcode:
            self.description_entry.setFocus()
            return
        product = self._get_or_register_product(
            barcode, self.description_entry.text()
        )
        if not product:
            self.barcode_entry.setFocus()
            return
        self.barcode_entry.setText(product[1])
        self.description_entry.setText(product[2])
        self.quantity_entry.setFocus()

    def _add_item(self):
        barcode = normalize_barcode(self.barcode_entry.text())
        description = self.description_entry.text().strip()
        quantity_text = self.quantity_entry.text().strip().replace(",", ".")
        try:
            quantity = float(quantity_text)
            if not math.isfinite(quantity) or quantity <= 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(
                self,
                "Quantidade inválida",
                "Informe um número maior que zero, por exemplo: 1 ou 0,5.",
            )
            self.quantity_entry.setFocus()
            self.quantity_entry.selectAll()
            return
        product_id = None
        if barcode:
            product = self._get_or_register_product(barcode, description)
            if not product:
                self.barcode_entry.setFocus()
                return
            product_id, barcode, description = product[:3]
        elif not description:
            QMessageBox.warning(
                self,
                "Campo obrigatório",
                "Informe a descrição do produto.",
            )
            self.description_entry.setFocus()
            return
        try:
            self.db.add_item(
                self.db.active_list()[0],
                barcode,
                description,
                quantity,
                product_id=product_id,
            )
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.critical(
                self,
                "Erro ao salvar",
                f"Não foi possível salvar o produto.\n\n{error}",
            )
            return
        self.barcode_entry.clear()
        self.description_entry.clear()
        self.quantity_entry.clear()
        self.refresh_active()
        self.barcode_entry.setFocus()

    def _remove_item(self):
        row = self.active_table.currentRow()
        if row < 0:
            QMessageBox.information(
                self,
                "Nenhum item selecionado",
                "Selecione um item para remover.",
            )
            return
        item = self.active_table.item(row, 0)
        if item is None:
            return
        if (
            QMessageBox.question(
                self,
                "Confirmar remoção",
                "Deseja remover o item selecionado?",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        if not self.db.remove_item(
            item.data(Qt.ItemDataRole.UserRole)
        ):
            QMessageBox.warning(
                self,
                "Item não removido",
                "O item já não pertence à lista ativa.",
            )
        self.refresh_active()

    def _close_list(self):
        active = self.db.active_list()
        count = self.db.stats()[0]
        if count == 0:
            QMessageBox.warning(
                self,
                "Lista vazia",
                "Adicione pelo menos um produto antes da baixa.",
            )
            return
        if (
            QMessageBox.question(
                self,
                "Confirmar baixa",
                f"Fechar a Lista {active[1]} com "
                f"{count} lançamento(s)?",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            self.db.close_active_list(active[0])
        except (sqlite3.Error, RuntimeError) as error:
            QMessageBox.critical(
                self, "Erro ao fechar lista", str(error)
            )
            return
        self.refresh_active()
        QMessageBox.information(
            self,
            "Baixa realizada",
            "Lista fechada e nova lista aberta com sucesso.",
        )

    def _set_theme(self, theme):
        self.theme = theme
        self.wallpaper_theme = False
        self.wallpaper_check.blockSignals(True)
        self.wallpaper_check.setChecked(False)
        self.wallpaper_check.blockSignals(False)
        self.wallpaper_timer.stop()
        self.apply_theme()
        self._save_preferences()

    def _choose_accent(self):
        chosen = QColorDialog.getColor(
            QColor(self.accent),
            self,
            "Escolha a cor de destaque",
        )
        if chosen.isValid():
            self.accent = chosen.name().upper()
            self.wallpaper_theme = False
            self.wallpaper_check.blockSignals(True)
            self.wallpaper_check.setChecked(False)
            self.wallpaper_check.blockSignals(False)
            self.wallpaper_timer.stop()
            self.apply_theme()
            self._save_preferences()

    def _toggle_wallpaper_theme(self, enabled):
        self.wallpaper_theme = bool(enabled and Image is not None)
        if self.wallpaper_theme:
            self.wallpaper_timer.start()
            self._update_wallpaper_theme()
        else:
            self.wallpaper_timer.stop()
        self._save_preferences()

    @staticmethod
    def _wallpaper_path():
        if os.name != "nt":
            return ""
        buffer = ctypes.create_unicode_buffer(2048)
        try:
            if ctypes.windll.user32.SystemParametersInfoW(
                0x0073, len(buffer), buffer, 0
            ):
                return buffer.value if os.path.isfile(buffer.value) else ""
        except (AttributeError, OSError):
            pass
        return ""

    def _update_wallpaper_theme(self):
        if not self.wallpaper_theme or Image is None:
            return
        path = self._wallpaper_path()
        try:
            signature = (
                path,
                os.path.getmtime(path),
                os.path.getsize(path),
            )
        except OSError:
            return
        if signature == self._wallpaper_signature:
            return
        try:
            with Image.open(path) as image:
                sample = image.convert("RGB")
                sample.thumbnail((72, 72))
                pixels = list(sample.getdata())
            if not pixels:
                return
            luminance = sum(
                0.2126 * red + 0.7152 * green + 0.0722 * blue
                for red, green, blue in pixels
            ) / len(pixels)
            colorful = [
                pixel
                for pixel in pixels
                if max(pixel) - min(pixel) > 35
                and 45 < max(pixel) < 235
            ]
            source = colorful or pixels
            red = int(sum(pixel[0] for pixel in source) / len(source))
            green = int(sum(pixel[1] for pixel in source) / len(source))
            blue = int(sum(pixel[2] for pixel in source) / len(source))
            self.accent = f"#{red:02X}{green:02X}{blue:02X}"
            self.theme = "dark" if luminance < 128 else "light"
            self._wallpaper_signature = signature
            self.apply_theme()
            self._save_preferences()
        except (OSError, ValueError, ZeroDivisionError):
            pass

    def apply_theme(self):
        palette = self.PALETTES[self.theme]
        accent_text = contrast_text(self.accent)
        accent_hover = adjusted_color(
            self.accent, 0.88 if self.theme == "dark" else 0.93
        )
        self.setStyleSheet(f"""
            * {{
                font-family: "Segoe UI";
                font-size: 10pt;
                color: {palette["text"]};
            }}
            QMainWindow, QDialog, QWidget#root, QStackedWidget#pageStack {{
                background: {palette["window"]};
            }}
            QFrame#sidebar {{
                background: {palette["sidebar"]};
                border: 1px solid {palette["border"]};
                border-radius: 17px;
            }}
            QLabel#brandIcon {{
                background: {self.accent};
                color: {accent_text};
                border-radius: 13px;
                font-weight: 700;
                font-size: 10pt;
            }}
            QLabel#brandOverline, QLabel#eyebrow,
            QLabel#shortcutTitle {{
                color: {self.accent};
                font-size: 8pt;
                font-weight: 700;
            }}
            QLabel#brandName {{
                font-size: 13pt;
                font-weight: 600;
            }}
            QLabel#navLabel, QLabel#statCaption {{
                color: {palette["muted"]};
                font-size: 8pt;
                font-weight: 700;
            }}
            QLabel#sidebarFooter, QLabel#shortcutText,
            QLabel#pageSubtitle, QLabel#sectionHint,
            QLabel#fieldLabel, QLabel#badgeCaption {{
                color: {palette["muted"]};
            }}
            QLabel#sidebarFooter {{
                font-size: 9pt;
            }}
            QLabel#shortcutText {{
                font-size: 9pt;
                line-height: 1.4;
            }}
            QLabel#pageTitle {{
                font-size: 24pt;
                font-weight: 600;
            }}
            QLabel#dialogTitle {{
                font-size: 20pt;
                font-weight: 600;
            }}
            QLabel#pageTitle[compact="true"] {{
                font-size: 19pt;
            }}
            QLabel#pageSubtitle {{
                font-size: 9.5pt;
            }}
            QLabel#pageSubtitle[compact="true"] {{
                font-size: 9pt;
            }}
            QLabel#eyebrow[compact="true"] {{
                font-size: 7.5pt;
            }}
            QLabel#sectionTitle {{
                font-size: 11pt;
                font-weight: 600;
            }}
            QLabel#statValue {{
                font-size: 22pt;
                font-weight: 600;
            }}
            QLabel#statValue[compact="true"] {{
                font-size: 17pt;
            }}
            QLabel#badgeValue {{
                font-size: 12pt;
                font-weight: 600;
            }}
            QFrame#card, QFrame#headerBadge {{
                background: {palette["card"]};
                border: 1px solid {palette["border"]};
                border-radius: 16px;
            }}
            QFrame#shortcutCard {{
                background: {palette["surface"]};
                border: 0;
                border-radius: 13px;
            }}
            QLabel#dialogHint {{
                background: {palette["surface"]};
                color: {palette["muted_strong"]};
                border: 1px solid {palette["border"]};
                border-radius: 10px;
                padding: 10px 12px;
            }}
            QPushButton {{
                min-height: 38px;
                padding: 0 15px;
                border-radius: 11px;
                border: 1px solid {palette["border"]};
                background: {palette["surface"]};
                color: {palette["text"]};
                font-weight: 500;
            }}
            QPushButton[compact="true"] {{
                min-height: 36px;
                max-height: 36px;
                padding: 0 13px;
            }}
            QPushButton:hover {{
                background: {palette["surface_hover"]};
            }}
            QPushButton:pressed {{
                padding-top: 1px;
            }}
            QPushButton[nav="true"] {{
                text-align: left;
                padding-left: 16px;
                min-height: 42px;
                border: 0;
                background: transparent;
                color: {palette["muted_strong"]};
            }}
            QPushButton[nav="true"]:hover {{
                background: {palette["surface"]};
                color: {palette["text"]};
            }}
            QPushButton[nav="true"][active="true"] {{
                background: {palette["surface"]};
                color: {self.accent};
                font-weight: 600;
            }}
            QPushButton#primaryButton {{
                background: {self.accent};
                color: {accent_text};
                border-color: {self.accent};
                font-weight: 600;
            }}
            QPushButton#primaryButton:hover {{
                background: {accent_hover};
                border-color: {accent_hover};
            }}
            QPushButton#secondaryButton {{
                background: {palette["surface"]};
                color: {palette["text"]};
            }}
            QPushButton#dangerButton {{
                background: {palette["danger"]};
                color: #FFFFFF;
                border-color: {palette["danger"]};
                font-weight: 600;
            }}
            QLineEdit {{
                min-height: 42px;
                padding: 0 13px;
                background: {palette["input"]};
                color: {palette["text"]};
                border: 1px solid {palette["border"]};
                border-radius: 11px;
                selection-background-color: {self.accent};
                selection-color: {accent_text};
            }}
            QLineEdit[compact="true"] {{
                min-height: 36px;
                max-height: 36px;
                padding: 0 11px;
            }}
            QLineEdit:focus {{
                border: 1px solid {self.accent};
            }}
            QLineEdit::placeholder {{
                color: {palette["muted"]};
            }}
            QComboBox {{
                min-height: 42px;
                padding: 0 12px;
                background: {palette["input"]};
                color: {palette["text"]};
                border: 1px solid {palette["border"]};
                border-radius: 11px;
            }}
            QComboBox:focus {{
                border: 1px solid {self.accent};
            }}
            QComboBox::drop-down {{
                width: 28px;
                border: 0;
            }}
            QComboBox QAbstractItemView {{
                background: {palette["card"]};
                color: {palette["text"]};
                border: 1px solid {palette["border"]};
                selection-background-color: {self.accent};
                selection-color: {accent_text};
                outline: 0;
                padding: 5px;
            }}
            QTableWidget {{
                background: transparent;
                alternate-background-color: {palette["surface"]};
                border: 0;
                outline: 0;
                gridline-color: {palette["border"]};
                selection-background-color: {self.accent};
                selection-color: {accent_text};
            }}
            QTableWidget::item {{
                border-bottom: 1px solid {palette["border"]};
                padding: 6px 9px;
            }}
            QTableWidget::item:selected {{
                background: {self.accent};
                color: {accent_text};
            }}
            QToolButton#copyBarcodeButton {{
                background: transparent;
                color: {palette["muted_strong"]};
                border: 0;
                border-radius: 7px;
                font-size: 15px;
                font-weight: 600;
                padding: 0;
            }}
            QToolButton#copyBarcodeButton:hover,
            QToolButton#copyBarcodeButton:focus {{
                background: {palette["surface_hover"]};
                color: {self.accent};
            }}
            QToolButton#copyBarcodeButton:pressed {{
                background: {palette["border"]};
            }}
            QHeaderView::section {{
                background: {palette["header"]};
                color: {palette["muted_strong"]};
                border: 0;
                border-right: 1px solid {palette["border"]};
                padding: 7px 9px;
                font-size: 9pt;
                font-weight: 500;
            }}
            QSplitter::handle {{
                background: {palette["window"]};
                width: 10px;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 10px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical {{
                background: {palette["surface_hover"]};
                min-height: 30px;
                border-radius: 4px;
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{
                height: 0;
            }}
            QCheckBox {{
                spacing: 9px;
                color: {palette["text"]};
            }}
            QCheckBox::indicator {{
                width: 20px;
                height: 20px;
                border: 1px solid {palette["border"]};
                border-radius: 6px;
                background: {palette["surface"]};
            }}
            QCheckBox::indicator:checked {{
                background: {self.accent};
                border-color: {self.accent};
            }}
            QFrame#accentPreview {{
                background: {self.accent};
                border: 1px solid {palette["border"]};
                border-radius: 11px;
            }}
            QToolTip {{
                background: {palette["surface"]};
                color: {palette["text"]};
                border: 1px solid {palette["border"]};
                padding: 6px;
            }}
        """)
        self.dark_button.setEnabled(self.theme != "dark")
        self.light_button.setEnabled(self.theme != "light")
        self._apply_windows_titlebar()

    def _apply_windows_titlebar(self):
        if os.name != "nt" or not self.winId():
            return
        try:
            value = ctypes.c_int(1 if self.theme == "dark" else 0)
            hwnd = int(self.winId())
            for attribute in (20, 19):
                result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd,
                    attribute,
                    ctypes.byref(value),
                    ctypes.sizeof(value),
                )
                if result == 0:
                    break
        except (AttributeError, OSError):
            pass

    def closeEvent(self, event):
        self.active_age_timer.stop()
        self._save_preferences()
        self.db.close()
        super().closeEvent(event)


def main():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                WINDOWS_APP_ID
            )
        except (AttributeError, OSError):
            pass
    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("Controle de Uso Interno")
    application.setOrganizationName("Plataforma Administrativa")
    application.setStyle("Fusion")
    application.setFont(QFont("Segoe UI", 10))
    window = App()
    window.show()
    return application.exec()


if __name__ == '__main__':
    raise SystemExit('Inicie a plataforma pelo Iniciar.cmd da pasta raiz.')
