"""
database.py - Database Schema, DDL, Connection Factory & Financial Engine
Sistema de Controle de Compras por Convênios (ENTIDADE A / ENTIDADE B)

Provides:
- SQLite connection factory with WAL mode, normal synchronous, and PRAGMA foreign_keys = ON
- Normalized schema DDL for clientes, vendas, parcelas, fechamentos, configuracoes
- Idempotent schema initialization (init_db) with default settings seeding
- Key-value configuration helpers (get_config, set_config)
- Zero-float exact monetary math engine (split_installments) with cent remainder distribution
- Calendar due date scheduler (calculate_installments_schedule) with fixed day 10 and modular year rollover
- Monthly closing reconciliation math (reconcile_closing)
- Brazilian Real currency and date/competency formatting helpers
- Atomic transaction operations for sales lifecycle (create_venda_atomica, recalcular_venda_atomica,
  desativar_venda_atomica, obter_venda_detalhada)
"""

import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import os
from pathlib import Path
import re
import sqlite3
from typing import Dict, List, Optional, Tuple, Union

# Default database filename in application root
DEFAULT_DB_FILENAME = "controle_convenios.db"

# Brazilian month names for competency formatting
MESES_PT = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Março",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}

# Regex to validate ISO competency YYYY-MM
COMPETENCIA_REGEX = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


# ============================================================================
# 1. Connection Factory & Path Resolution
# ============================================================================

def get_default_db_path() -> str:
    """Returns absolute path to default production database file in application root."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), DEFAULT_DB_FILENAME)


def get_connection(db_path: Optional[Union[str, Path]] = None) -> sqlite3.Connection:
    """
    Creates and returns a configured SQLite connection.

    Enforces:
    - PRAGMA foreign_keys = ON; (Referential integrity active)
    - PRAGMA journal_mode = WAL; (High-concurrency Write-Ahead Logging for disk files)
    - PRAGMA synchronous = NORMAL; (Fast, safe disk commits under WAL)
    - row_factory = sqlite3.Row (Dict-like row column access)

    :param db_path: Optional file path or ':memory:'. If None, uses default database path.
    :return: Configured sqlite3.Connection instance.
    """
    if db_path is None:
        target_path = get_default_db_path()
    else:
        target_path = str(db_path)

    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row

    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")

    # WAL mode applies to disk-backed databases; harmlessly ignored or skipped on :memory:
    if target_path != ":memory:" and not target_path.startswith("file::memory:"):
        cursor.execute("PRAGMA journal_mode = WAL;")
        cursor.execute("PRAGMA synchronous = NORMAL;")

    cursor.close()
    return conn


# ============================================================================
# 2. Database Schema DDL & Initialization
# ============================================================================

SCHEMA_DDL = """
-- 1. CLIENTES (EMPLOYEES)
CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL CHECK (length(trim(nome)) > 0),
    numero_cartao TEXT NOT NULL UNIQUE CHECK (length(trim(numero_cartao)) > 0),
    empresa TEXT NOT NULL CHECK (empresa IN ('ENTIDADE A', 'ENTIDADE B')),
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);

-- 2. VENDAS (PURCHASES)
CREATE TABLE IF NOT EXISTS vendas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    empresa TEXT NOT NULL CHECK (empresa IN ('ENTIDADE A', 'ENTIDADE B')),
    data_venda TEXT NOT NULL,
    valor_total TEXT NOT NULL CHECK (CAST(valor_total AS REAL) > 0),
    total_parcelas INTEGER NOT NULL CHECK (total_parcelas >= 1),
    primeira_competencia TEXT NOT NULL,
    descricao TEXT DEFAULT '',
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);

-- 3. PARCELAS (INSTALLMENTS)
CREATE TABLE IF NOT EXISTS parcelas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    venda_id INTEGER NOT NULL REFERENCES vendas(id) ON DELETE CASCADE,
    numero_parcela INTEGER NOT NULL CHECK (numero_parcela >= 1),
    total_parcelas INTEGER CHECK (total_parcelas IS NULL OR total_parcelas >= 1),
    valor TEXT NOT NULL CHECK (CAST(valor AS REAL) > 0),
    vencimento TEXT NOT NULL,
    competencia TEXT NOT NULL,
    empresa TEXT CHECK (empresa IS NULL OR empresa IN ('ENTIDADE A', 'ENTIDADE B')),
    conferido INTEGER NOT NULL DEFAULT 0 CHECK (conferido IN (0, 1)),
    data_conferencia TEXT,
    UNIQUE(venda_id, numero_parcela)
);

-- 4. FECHAMENTOS (MONTHLY RECONCILIATIONS)
CREATE TABLE IF NOT EXISTS fechamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competencia TEXT NOT NULL,
    empresa TEXT NOT NULL CHECK (empresa IN ('ENTIDADE A', 'ENTIDADE B')),
    valor_esperado TEXT NOT NULL,
    valor_recebido TEXT NOT NULL,
    diferenca TEXT NOT NULL,
    situacao TEXT NOT NULL DEFAULT '' CHECK (situacao IN ('Sobra', 'Falta', 'Conferido', '')),
    data_conferencia TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    observacao TEXT DEFAULT '',
    UNIQUE(competencia, empresa)
);

-- 5. CONFIGURACOES (SETTINGS KEY-VALUE)
CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY CHECK (length(trim(chave)) > 0),
    valor TEXT NOT NULL
);

-- PERFORMANCE & QUERY INDEXES
CREATE INDEX IF NOT EXISTS idx_clientes_cartao ON clientes(numero_cartao);
CREATE INDEX IF NOT EXISTS idx_clientes_nome ON clientes(nome);
CREATE INDEX IF NOT EXISTS idx_clientes_empresa ON clientes(empresa);

CREATE INDEX IF NOT EXISTS idx_vendas_cliente ON vendas(cliente_id);
CREATE INDEX IF NOT EXISTS idx_vendas_empresa ON vendas(empresa);
CREATE INDEX IF NOT EXISTS idx_vendas_competencia ON vendas(primeira_competencia);

CREATE INDEX IF NOT EXISTS idx_parcelas_competencia ON parcelas(competencia);
CREATE INDEX IF NOT EXISTS idx_parcelas_comp_emp ON parcelas(competencia, empresa);
CREATE INDEX IF NOT EXISTS idx_parcelas_venda ON parcelas(venda_id);
CREATE INDEX IF NOT EXISTS idx_parcelas_vencimento ON parcelas(vencimento);

CREATE INDEX IF NOT EXISTS idx_fechamentos_comp_emp ON fechamentos(competencia, empresa);
"""

DEFAULT_CONFIGURATIONS = [
    ("tema", "Escuro"),
    ("cor_destaque", "Azul"),
    ("taxa_liquida", "0.90"),
]


def init_db(db_path: Optional[Union[str, Path]] = None) -> None:
    """
    Initializes database schema, indexes, and default configurations.
    Idempotent: safe to run repeatedly on new or existing databases.
    """
    conn = get_connection(db_path)
    try:
        with conn:
            conn.executescript(SCHEMA_DDL)
            for chave, valor in DEFAULT_CONFIGURATIONS:
                conn.execute(
                    "INSERT OR IGNORE INTO configuracoes (chave, valor) VALUES (?, ?);",
                    (chave, valor),
                )
    finally:
        conn.close()


def reset_db(db_path: Optional[Union[str, Path]] = None) -> None:
    """Drops all application tables (used for testing or clean resets)."""
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute("PRAGMA foreign_keys = OFF;")
            tables = ["fechamentos", "parcelas", "vendas", "clientes", "configuracoes"]
            for table in tables:
                conn.execute(f"DROP TABLE IF EXISTS {table};")
            conn.execute("PRAGMA foreign_keys = ON;")
    finally:
        conn.close()


# ============================================================================
# 3. Configuration Helpers
# ============================================================================

def get_config(chave: str, default: str = "", db_path: Optional[Union[str, Path]] = None) -> str:
    """Retrieves configuration string from configuracoes table."""
    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT valor FROM configuracoes WHERE chave = ?;", (chave,))
        row = cursor.fetchone()
        return row["valor"] if row else default
    finally:
        conn.close()


def set_config(chave: str, valor: str, db_path: Optional[Union[str, Path]] = None) -> None:
    """Persists or updates configuration setting in configuracoes table."""
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor;",
                (chave, valor),
            )
    finally:
        conn.close()


# ============================================================================
# 4. Exact Monetary & Calendar Math Engine
# ============================================================================

def split_installments(total_venda: Union[Decimal, str, int], num_parcelas: int) -> List[Decimal]:
    """
    Divide total sale value into N installments with exact cent allocation.

    Remainder cents are distributed across the last installments so that
    sum(parcelas) == total_venda exactly, with zero floating point error.

    Example:
        split_installments(Decimal("100.00"), 3)
        -> [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]

    Args:
        total_venda: Total purchase amount as Decimal, string, or int.
                     Floats are strictly rejected to prevent precision loss.
        num_parcelas: Total number of installments (integer >= 1).

    Returns:
        List of Decimal objects each quantized to 2 decimal places.

    Raises:
        TypeError: If total_venda is a float or num_parcelas is not an int.
        ValueError: If total_venda <= 0 or num_parcelas < 1.
    """
    if isinstance(total_venda, float):
        raise TypeError(
            "Valores em float são proibidos para cálculos monetários. "
            "Utilize decimal.Decimal ou string (ex: Decimal('100.00'))."
        )

    if isinstance(num_parcelas, bool) or not isinstance(num_parcelas, int):
        raise TypeError("A quantidade de parcelas deve ser um número inteiro.")

    if num_parcelas < 1:
        raise ValueError("A quantidade de parcelas deve ser maior ou igual a 1.")

    if not isinstance(total_venda, Decimal):
        try:
            total_venda = Decimal(str(total_venda).strip())
        except (InvalidOperation, ValueError) as err:
            raise ValueError(f"Valor monetário inválido: '{total_venda}'.") from err

    # Normalize to 2 decimal places
    total_venda = total_venda.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if total_venda <= Decimal("0.00"):
        raise ValueError("O valor total da venda deve ser estritamente maior que zero.")

    # Convert total amount to integer cents
    total_cents = int(total_venda * 100)
    base_cents = total_cents // num_parcelas
    rem_cents = total_cents % num_parcelas

    # Distribute remainder cents to the last rem_cents installments
    threshold_idx = num_parcelas - rem_cents

    parcelas: List[Decimal] = []
    for i in range(num_parcelas):
        cents = base_cents + (1 if i >= threshold_idx else 0)
        parcela_dec = (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))
        parcelas.append(parcela_dec)

    # Invariant assertion: exact sum equality
    assert sum(parcelas) == total_venda, (
        f"Violação de invariante financeira: soma das parcelas ({sum(parcelas)}) "
        f"diverge do valor total da venda ({total_venda})."
    )

    return parcelas


def calculate_installments_schedule(competencia_inicial: str, num_parcelas: int) -> List[Tuple[str, str]]:
    """
    Generate competency and due date schedule for N installments starting at competencia_inicial.

    Uses calendar modular arithmetic to accurately roll over months and years.
    Never uses +30 days drift. Every due date is strictly fixed on day 10.

    Args:
        competencia_inicial: Starting competency in 'YYYY-MM' format (or 'YYYY-MM-DD').
        num_parcelas: Number of installments (integer >= 1).

    Returns:
        List of tuples: [(competencia, vencimento), ...]
        where competencia is 'YYYY-MM' and vencimento is 'YYYY-MM-10'.

    Example:
        calculate_installments_schedule('2026-11', 4)
        -> [
            ('2026-11', '2026-11-10'),
            ('2026-12', '2026-12-10'),
            ('2027-01', '2027-01-10'),
            ('2027-02', '2027-02-10')
        ]

    Raises:
        TypeError: If num_parcelas is not an integer or competencia_inicial is not str.
        ValueError: If num_parcelas < 1 or competencia_inicial format is invalid.
    """
    if isinstance(num_parcelas, bool) or not isinstance(num_parcelas, int):
        raise TypeError("A quantidade de parcelas deve ser um número inteiro.")

    if num_parcelas < 1:
        raise ValueError("A quantidade de parcelas deve ser maior ou igual a 1.")

    if not isinstance(competencia_inicial, str):
        raise TypeError("A competência inicial deve ser uma string no formato 'AAAA-MM'.")

    clean_comp = competencia_inicial.strip()
    # Normalize if full date was passed (YYYY-MM-DD -> YYYY-MM)
    if len(clean_comp) >= 7 and "-" in clean_comp:
        clean_comp = clean_comp[:7]

    match = COMPETENCIA_REGEX.match(clean_comp)
    if not match:
        raise ValueError(
            f"Formato de competência inicial inválido: '{competencia_inicial}'. "
            "Esperado formato 'AAAA-MM' (ex: '2026-11')."
        )

    base_year = int(match.group(1))
    base_month = int(match.group(2))

    schedule: List[Tuple[str, str]] = []
    for i in range(num_parcelas):
        total_months = (base_year * 12 + (base_month - 1)) + i
        cur_year = total_months // 12
        cur_month = (total_months % 12) + 1

        comp = f"{cur_year:04d}-{cur_month:02d}"
        venc = f"{cur_year:04d}-{cur_month:02d}-10"
        schedule.append((comp, venc))

    return schedule


def reconcile_closing(
    valor_recebido: Union[Decimal, str, int],
    valor_esperado: Union[Decimal, str, int],
) -> Tuple[Decimal, str]:
    """
    Compute difference and situation for monthly financial closing.

    Formula:
        diferenca = valor_recebido - valor_esperado

    Classification:
        diferenca > 0 -> 'Sobra'
        diferenca < 0 -> 'Falta'
        diferenca == 0 -> 'Conferido'

    Args:
        valor_recebido: Amount received from the entity (Decimal, str, or int).
        valor_esperado: Expected installment total for competency & company.

    Returns:
        Tuple of (diferenca: Decimal, situacao: str).

    Raises:
        TypeError: If either value is a float.
        ValueError: If conversion to Decimal fails.
    """
    if isinstance(valor_recebido, float) or isinstance(valor_esperado, float):
        raise TypeError(
            "Valores em float são proibidos para cálculos de fechamento. "
            "Utilize decimal.Decimal ou string."
        )

    def _to_decimal(val: Union[Decimal, str, int], name: str) -> Decimal:
        if isinstance(val, Decimal):
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        try:
            return Decimal(str(val).strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError) as err:
            raise ValueError(f"Valor inválido para {name}: '{val}'.") from err

    rec = _to_decimal(valor_recebido, "valor_recebido")
    esp = _to_decimal(valor_esperado, "valor_esperado")

    diferenca = rec - esp

    if diferenca > Decimal("0.00"):
        situacao = "Sobra"
    elif diferenca < Decimal("0.00"):
        situacao = "Falta"
    else:
        situacao = "Conferido"

    return diferenca, situacao


def format_currency_br(valor: Union[Decimal, str, int]) -> str:
    """
    Format a Decimal monetary value into Brazilian Real representation.

    Examples:
        Decimal('150.00')    -> 'R$ 150,00'
        Decimal('1234567.89') -> 'R$ 1.234.567,89'
        Decimal('-50.00')     -> '-R$ 50,00'
        Decimal('0.00')       -> 'R$ 0,00'

    Args:
        valor: Monetary value to format.

    Returns:
        Formatted Brazilian Real currency string.
    """
    if isinstance(valor, float):
        raise TypeError("Valores float são proibidos; utilize Decimal.")

    if not isinstance(valor, Decimal):
        try:
            valor = Decimal(str(valor).strip())
        except (InvalidOperation, ValueError) as err:
            raise ValueError(f"Valor monetário inválido: '{valor}'.") from err

    valor = valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    is_negative = valor < Decimal("0.00")
    abs_val = abs(valor)

    en_formatted = f"{abs_val:,.2f}"
    br_formatted = en_formatted.replace(",", "X").replace(".", ",").replace("X", ".")

    prefix = "-R$ " if is_negative else "R$ "
    return f"{prefix}{br_formatted}"


def parse_currency_br(texto: str) -> Decimal:
    """
    Parse a Brazilian currency string into a sanitized Decimal.

    Accepts formats:
        'R$ 150,00' -> Decimal('150.00')
        '1.234,56'  -> Decimal('1234.56')
        '100'       -> Decimal('100.00')
        '33,33'     -> Decimal('33.33')
        '-R$ 50,00' -> Decimal('-50.00')

    Args:
        texto: User-entered currency string.

    Returns:
        Decimal quantized to 2 decimal places.

    Raises:
        ValueError: If text is empty or invalid currency string.
    """
    if not isinstance(texto, str):
        raise TypeError("O valor de entrada deve ser uma string.")

    clean = texto.strip()
    if not clean:
        raise ValueError("O campo de valor monetário não pode estar vazio.")

    is_negative = "-" in clean
    clean = re.sub(r"[R$\s\-]", "", clean)

    if "," in clean and "." in clean:
        clean = clean.replace(".", "").replace(",", ".")
    elif "," in clean:
        clean = clean.replace(",", ".")
    elif "." in clean:
        parts = clean.split(".")
        if len(parts[-1]) == 3 and len(parts) > 1:
            clean = clean.replace(".", "")

    try:
        dec = Decimal(clean).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as err:
        raise ValueError(f"Não foi possível converter '{texto}' para valor monetário válido.") from err

    if is_negative:
        dec = -dec

    return dec


def format_competencia_display(competencia: str) -> str:
    """
    Format ISO 'YYYY-MM' competency into Portuguese textual title.

    Examples:
        '2026-09' -> 'Setembro de 2026'
        '2027-01' -> 'Janeiro de 2027'

    Args:
        competencia: ISO competency string 'YYYY-MM'.

    Returns:
        Formatted Portuguese competency label.
    """
    clean = str(competencia).strip()[:7]
    match = COMPETENCIA_REGEX.match(clean)
    if not match:
        return str(competencia)

    year = match.group(1)
    month = int(match.group(2))
    nome_mes = MESES_PT.get(month, f"Mês {month}")
    return f"{nome_mes} de {year}"


def format_date_br(iso_date: str) -> str:
    """
    Convert ISO date 'YYYY-MM-DD' to Brazilian date format 'DD/MM/YYYY'.

    Example:
        '2026-11-10' -> '10/11/2026'
    """
    clean = str(iso_date).strip()
    parts = clean.split("-")
    if len(parts) == 3 and len(parts[0]) == 4:
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return clean


def parse_date_br_to_iso(br_date: str) -> str:
    """
    Convert Brazilian date format 'DD/MM/YYYY' to ISO 'YYYY-MM-DD'.

    Example:
        '10/11/2026' -> '2026-11-10'
    """
    clean = str(br_date).strip()
    parts = clean.split("/")
    if len(parts) == 3 and len(parts[2]) == 4:
        return f"{parts[2]}-{parts[1]}-{parts[0]}"
    return clean


# ============================================================================
# 5. Atomic Transactions & Historical Company Binding
# ============================================================================

def create_venda_atomica(
    cliente_id: int,
    valor_total: Union[Decimal, str, int],
    num_parcelas: int,
    competencia_inicial: str,
    descricao: str = "",
    db_path: Optional[Union[str, Path]] = None,
    data_venda: Optional[str] = None,
) -> int:
    """
    Creates a sale and generates all installment rows atomically in SQLite.

    Guarantees:
    1. ACID Atomicity: Vendas header and all Parcelas rows are inserted within
       a single SQLite transaction. Any error triggers an immediate rollback.
    2. Historical Binding: Permanently snapshots clientes.empresa into vendas.empresa.
    3. Remainder Cent Precision: sum(parcelas.valor) == valor_total down to the cent.
    4. Calendar Precision: All due dates fall strictly on day 10 (YYYY-MM-10).

    :param cliente_id: Integer ID of an active client in `clientes`.
    :param valor_total: Total purchase value as Decimal (> 0.00). Floats rejected.
    :param num_parcelas: Total number of installments (integer >= 1).
    :param competencia_inicial: Initial competency string 'YYYY-MM'.
    :param descricao: Optional memo/description.
    :param db_path: Path to database or ':memory:'. None uses default DB.
    :param data_venda: Sale date 'YYYY-MM-DD'. If None, defaults to current date.
    :return: The generated integer `id` of the created sale.
    :raises TypeError: If valor_total is float or num_parcelas is not int.
    :raises ValueError: If client not found, client inactive, or values invalid.
    """
    if isinstance(valor_total, float):
        raise TypeError(
            "Valores em float são proibidos para cálculos monetários. "
            "Utilize decimal.Decimal ou string."
        )

    if isinstance(num_parcelas, bool) or not isinstance(num_parcelas, int):
        raise TypeError("A quantidade de parcelas deve ser um número inteiro.")

    if num_parcelas < 1:
        raise ValueError("A quantidade de parcelas deve ser maior ou igual a 1.")

    if isinstance(cliente_id, bool) or not isinstance(cliente_id, int):
        raise TypeError("O ID do cliente deve ser um número inteiro.")

    if cliente_id < 1:
        raise ValueError("ID do cliente inválido.")

    if not isinstance(valor_total, Decimal):
        try:
            valor_total = Decimal(str(valor_total)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        except (InvalidOperation, ValueError) as err:
            raise ValueError(f"Valor monetário inválido: '{valor_total}'.") from err
    else:
        valor_total = valor_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if valor_total <= Decimal("0.00"):
        raise ValueError("O valor total da venda deve ser estritamente maior que zero.")

    if data_venda is None or not str(data_venda).strip():
        data_venda = datetime.date.today().isoformat()
    else:
        data_venda = str(data_venda).strip()
        if len(data_venda) != 10:
            raise ValueError(
                f"Data da venda inválida: '{data_venda}'. Esperado formato 'AAAA-MM-DD'."
            )

    valores_parcelas = split_installments(valor_total, num_parcelas)
    agenda_parcelas = calculate_installments_schedule(competencia_inicial, num_parcelas)

    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.cursor()

            # Query client and validate active status
            cursor.execute(
                "SELECT id, nome, numero_cartao, empresa, ativo FROM clientes WHERE id = ?;",
                (cliente_id,),
            )
            cliente_row = cursor.fetchone()

            if not cliente_row:
                raise ValueError(f"Cliente ID {cliente_id} não encontrado no sistema.")

            if cliente_row["ativo"] == 0:
                raise ValueError(
                    f"Cliente '{cliente_row['nome']}' (Cartão: {cliente_row['numero_cartao']}) "
                    f"está inativo e não pode realizar novas compras."
                )

            # Lock historical company snapshot
            empresa_historica = cliente_row["empresa"]
            if empresa_historica not in ("ENTIDADE A", "ENTIDADE B"):
                raise ValueError(
                    f"Empresa inválida vinculada ao cadastro do cliente: '{empresa_historica}'."
                )

            # Insert sale header
            sql_insert_venda = """
                INSERT INTO vendas (
                    cliente_id, empresa, data_venda, valor_total,
                    total_parcelas, primeira_competencia, descricao, ativo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1);
            """
            cursor.execute(
                sql_insert_venda,
                (
                    cliente_id,
                    empresa_historica,
                    data_venda,
                    f"{valor_total:.2f}",
                    num_parcelas,
                    agenda_parcelas[0][0],
                    descricao.strip() if descricao else "",
                ),
            )
            venda_id = cursor.lastrowid

            # Insert all installments
            sql_insert_parcela = """
                INSERT INTO parcelas (
                    venda_id, numero_parcela, total_parcelas, empresa,
                    valor, vencimento, competencia, conferido
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0);
            """
            params = [
                (
                    venda_id,
                    idx,
                    num_parcelas,
                    empresa_historica,
                    f"{val:.2f}",
                    venc,
                    comp,
                )
                for idx, (val, (comp, venc)) in enumerate(
                    zip(valores_parcelas, agenda_parcelas), start=1
                )
            ]
            cursor.executemany(sql_insert_parcela, params)

        return venda_id
    finally:
        conn.close()


def recalcular_venda_atomica(
    venda_id: int,
    novo_valor_total: Union[Decimal, str, int],
    novo_num_parcelas: int,
    nova_competencia_inicial: str,
    nova_descricao: Optional[str] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> None:
    """
    Recalculates and updates an existing sale and its installments atomically (Section 30).

    Guarantees:
    - Atomically replaces old installments with new ones.
    - STRICTLY PRESERVES original historical vendas.empresa even if the client has migrated.
    - Invariant: sum(novas_parcelas) == novo_valor_total exactly.
    """
    if isinstance(novo_valor_total, float):
        raise TypeError("Valores em float são proibidos.")

    if not isinstance(novo_valor_total, Decimal):
        novo_valor_total = Decimal(str(novo_valor_total)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    if novo_valor_total <= Decimal("0.00"):
        raise ValueError("O novo valor deve ser maior que zero.")

    if novo_num_parcelas < 1:
        raise ValueError("A quantidade de parcelas deve ser maior ou igual a 1.")

    novos_valores = split_installments(novo_valor_total, novo_num_parcelas)
    nova_agenda = calculate_installments_schedule(nova_competencia_inicial, novo_num_parcelas)

    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.cursor()

            # Retrieve existing sale and preserve historical empresa
            cursor.execute(
                "SELECT id, cliente_id, empresa, descricao FROM vendas WHERE id = ? AND ativo = 1;",
                (venda_id,),
            )
            venda = cursor.fetchone()
            if not venda:
                raise ValueError(f"Venda ID {venda_id} não encontrada ou inativa.")

            empresa_historica = venda["empresa"]
            descricao_final = (
                nova_descricao if nova_descricao is not None else venda["descricao"]
            )

            # Update sale header (preserving historical empresa)
            cursor.execute(
                """
                UPDATE vendas
                SET valor_total = ?, total_parcelas = ?, primeira_competencia = ?, descricao = ?
                WHERE id = ?;
                """,
                (
                    f"{novo_valor_total:.2f}",
                    novo_num_parcelas,
                    nova_agenda[0][0],
                    descricao_final,
                    venda_id,
                ),
            )

            # Delete old installments
            cursor.execute("DELETE FROM parcelas WHERE venda_id = ?;", (venda_id,))

            # Insert updated installments
            sql_insert = """
                INSERT INTO parcelas (
                    venda_id, numero_parcela, total_parcelas, empresa,
                    valor, vencimento, competencia, conferido
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0);
            """
            params = [
                (
                    venda_id,
                    idx,
                    novo_num_parcelas,
                    empresa_historica,
                    f"{val:.2f}",
                    venc,
                    comp,
                )
                for idx, (val, (comp, venc)) in enumerate(
                    zip(novos_valores, nova_agenda), start=1
                )
            ]
            cursor.executemany(sql_insert, params)
    finally:
        conn.close()


def desativar_venda_atomica(venda_id: int, db_path: Optional[Union[str, Path]] = None) -> None:
    """
    Performs soft deletion of a sale and logically excludes its installments (Section 31).
    """
    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE vendas SET ativo = 0 WHERE id = ?;", (venda_id,))
            if cursor.rowcount == 0:
                raise ValueError(f"Venda ID {venda_id} não encontrada.")
    finally:
        conn.close()


def obter_venda_detalhada(
    venda_id: int, db_path: Optional[Union[str, Path]] = None
) -> Optional[Dict]:
    """
    Fetches complete sale record along with client info and all installment rows.
    """
    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT v.*, c.nome as cliente_nome, c.numero_cartao as cliente_cartao,
                   c.empresa as cliente_empresa_atual
            FROM vendas v
            JOIN clientes c ON v.cliente_id = c.id
            WHERE v.id = ?;
            """,
            (venda_id,),
        )
        venda_row = cursor.fetchone()
        if not venda_row:
            return None

        venda_dict = dict(venda_row)

        cursor.execute(
            """
            SELECT * FROM parcelas WHERE venda_id = ? ORDER BY numero_parcela ASC;
            """,
            (venda_id,),
        )
        parcelas = [dict(row) for row in cursor.fetchall()]
        venda_dict["parcelas"] = parcelas
        return venda_dict
    finally:
        conn.close()
