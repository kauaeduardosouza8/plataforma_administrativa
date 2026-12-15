"""
database.py
------------
Camada de persistência da aplicação. Toda a lógica de acesso a dados
(SQLite) fica isolada aqui, seguindo o princípio de separação de
responsabilidades (Single Responsibility Principle).

Nenhuma classe deste arquivo conhece ou importa qualquer coisa de UI
(PySide6). Isso permite testar a lógica de dados de forma independente
e também facilita trocar o backend de armazenamento no futuro
(ex.: migrar de SQLite para JSON ou outro banco) sem tocar na interface.

Tabelas:
    tasks       -> as tarefas em si (1 linha por tarefa)
    categories  -> categorias customizáveis criadas pelo usuário (nome + cor)
    settings    -> tabela chave/valor genérica para preferências do app
                   (usada hoje para persistir o tema claro/escuro escolhido)
"""

import sqlite3
import os
import calendar  # necessário para calcular corretamente as repetições mensais
from dataclasses import dataclass
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Optional

from plataforma_admin.safety import connect_auxiliary_readonly


# Caminho do banco de dados: fica na mesma pasta do executável/script,
# garantindo que os dados persistam localmente no computador do usuário.
DB_FILENAME = "tasks_data.db"
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_FILENAME)

# Categorias padrão criadas automaticamente na primeira execução, para que
# o usuário já tenha algo pronto para usar (e pode editar/excluir livremente).
DEFAULT_CATEGORIES = [
    ("Trabalho", "#5C6BC0"),
    ("Pessoal", "#26A69A"),
    ("Estudos", "#AB47BC"),
]


def normalize_scheduled_date(value: str) -> str:
    """Transfere somente domingos para a segunda-feira imediatamente seguinte."""
    scheduled = date.fromisoformat(value)
    if scheduled.weekday() == 6:
        scheduled += timedelta(days=1)
    return scheduled.isoformat()


@dataclass
class Category:
    """Representa uma categoria de atividade customizável (nome + cor)."""
    id: Optional[int]
    name: str
    color: str  # cor hexadecimal, ex.: "#5C6BC0"


@dataclass
class Task:
    """
    Representa uma tarefa (entidade de domínio).
    Uso de dataclass para reduzir boilerplate e deixar explícito
    o contrato de dados trafegado entre DB e UI.
    """
    id: Optional[int]
    title: str
    description: str
    task_date: str          # formato "YYYY-MM-DD" (data em que a tarefa aparece no dia)
    created_at: str         # timestamp ISO de criação
    start_time: Optional[str] = None  # horário de início esperado "HH:MM", ou None se sem horário
    end_time: Optional[str] = None    # horário de término esperado "HH:MM", ou None se sem horário
    completed: bool = False
    completed_at: Optional[str] = None
    priority: str = "normal"  # "low" | "normal" | "high"
    sort_order: int = 0        # posição manual da tarefa dentro do dia
    manual_order: bool = False # True quando o usuário já reordenou manualmente
    category_id: Optional[int] = None
    recurrence: str = "none"  # "none" | "daily" | "weekly" | "monthly"
    recurrence_days: str = ""  # códigos separados por vírgula, ex. "mon,wed,fri" (só usado quando recurrence == "weekly")
    recurrence_count: int = 0  # quantidade de ocorrências futuras a gerar
    difficulty: str = "medium"    # "easy" | "medium" | "hard"
    postpone_reason: str = ""      # último motivo informado ao adiar
    category_name: Optional[str] = None   # preenchido via JOIN, não persistido diretamente
    category_color: Optional[str] = None  # preenchido via JOIN, não persistido diretamente
    parent_id: Optional[int] = None       # id da tarefa "mãe" que gerou esta ocorrência via
                                           # recorrência (None para tarefas base/avulsas)
    recurrence_date: Optional[str] = None  # data nominal, antes do ajuste de domingo

    @property
    def has_scheduled_time(self) -> bool:
        """True se a tarefa tem horário de início/término definidos pelo usuário."""
        return bool(self.start_time and self.end_time)

    def _combine_date_time(self, time_str: str) -> datetime:
        """Combina a data da tarefa (task_date) com um horário 'HH:MM' em um datetime único."""
        return datetime.strptime(f"{self.task_date} {time_str}", "%Y-%m-%d %H:%M")

    def start_datetime(self) -> datetime:
        """
        Datetime absoluto do início da janela de urgência.
        Se a tarefa tem horário definido, é o start_time real. Caso contrário
        (tarefa "sem horário"), usamos o início do dia (00:00) — a urgência
        passa a ser medida pelo dia inteiro, não por uma hora específica.
        """
        if self.has_scheduled_time:
            return self._combine_date_time(self.start_time)
        return self._combine_date_time("00:00")

    def end_datetime(self) -> datetime:
        """
        Datetime absoluto do fim da janela de urgência.
        Se a tarefa tem horário definido, é o end_time real. Caso contrário,
        usamos o fim do dia (23:59) — assim a barra fica verde se o dia da
        tarefa ainda está distante, e vermelha conforme o dia se aproxima
        do fim (ou já passou), exatamente como pedido para tarefas sem
        horário marcado.

        Suporta janelas "overnight" (ex.: início 23:00, término 01:00):
        quando o horário de término é menor ou igual ao de início, ele é
        interpretado como pertencente ao dia SEGUINTE, e não como uma
        janela inválida. Isso permite tarefas que atravessam a meia-noite
        sem quebrar o cálculo de urgência da DeadlineBar.
        """
        if self.has_scheduled_time:
            end_dt = self._combine_date_time(self.end_time)
            start_dt = self._combine_date_time(self.start_time)
            if end_dt <= start_dt:
                end_dt += timedelta(days=1)
            return end_dt
        return self._combine_date_time("23:59")


@dataclass
class ExternalEvent:
    """Lembrete somente leitura proveniente do Auxiliar de Cobranças."""
    id: int
    source_type: str
    source_id: int
    event_date: str
    title: str
    description: str
    client_name: str
    erp_code: str
    source_link_id: int
    active: bool
    sent: bool = False
    sent_at: Optional[str] = None
    source_created_at: Optional[str] = None


class DatabaseManager:
    """
    Gerencia a conexão e todas as operações CRUD com o SQLite.
    Cada método abre/fecha sua própria conexão (abordagem simples e segura
    para aplicações desktop single-user, evitando problemas de
    threads/conexões pendentes).
    """

    def __init__(self, db_path: str = DB_PATH, *, auxiliary_default: Optional[Path] = None,
                 auxiliary_override: Optional[Path] = None):
        self.db_path = db_path
        self.auxiliary_default = auxiliary_default
        self.auxiliary_override = auxiliary_override
        self._backup_before_external_events_migration()
        self._backup_before_sunday_scheduling_migration()
        self._backup_before_persistent_reminders_migration()
        self._init_schema()
        self._reschedule_sunday_items()
        self._restore_persistent_external_events()

    def _backup_before_sunday_scheduling_migration(self):
        """Preserva o banco antes de adicionar as datas originais ou mover domingos."""
        source = Path(self.db_path).resolve()
        if not source.is_file() or not source.stat().st_size:
            return
        read_conn = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        try:
            needs_backup = False
            for table, column, date_column, condition in (
                ("tasks", "recurrence_date", "task_date", "completed=0"),
                ("external_events", "source_event_date", "event_date", "active=1 AND sent=0"),
            ):
                columns = {row[1] for row in read_conn.execute(f"PRAGMA table_info({table})")}
                if not columns:
                    continue
                if column not in columns or read_conn.execute(
                    f"SELECT 1 FROM {table} WHERE {condition} "
                    f"AND strftime('%w',{date_column})='0' LIMIT 1"
                ).fetchone():
                    needs_backup = True
                    break
            if not needs_backup:
                return
            backup_dir = source.parent / "backups_migracao"
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_path = backup_dir / f"antes_ajuste_domingos_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            backup_conn = sqlite3.connect(backup_path)
            try:
                read_conn.backup(backup_conn)
                if backup_conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("A cópia de segurança dos agendamentos não ficou íntegra.")
            finally:
                backup_conn.close()
        finally:
            read_conn.close()

    def _reschedule_sunday_items(self):
        """Atualização idempotente dos agendamentos, sem reescrever conclusões."""
        with self._get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE tasks SET recurrence_date=task_date WHERE recurrence_date IS NULL")
            conn.execute(
                "UPDATE external_events SET source_event_date=event_date WHERE source_event_date IS NULL"
            )
            conn.execute(
                """UPDATE tasks SET task_date=date(task_date,'+1 day')
                   WHERE completed=0 AND strftime('%w',task_date)='0'"""
            )
            conn.execute(
                """UPDATE external_events SET event_date=date(event_date,'+1 day')
                   WHERE active=1 AND sent=0 AND strftime('%w',event_date)='0'"""
            )
            conn.commit()

    def _backup_before_external_events_migration(self) -> Optional[str]:
        """Cria uma cópia SQLite consistente antes da migração de integração."""
        source = Path(self.db_path)
        if not source.exists() or source.stat().st_size == 0:
            return None
        read_conn = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        try:
            tables = {
                row[0] for row in read_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if "external_events" in tables:
                columns = {
                    row[1] for row in read_conn.execute(
                        "PRAGMA table_info(external_events)"
                    )
                }
                if {"sent", "sent_at", "source_created_at"}.issubset(columns):
                    return None
            if source.resolve() == Path(DB_PATH).resolve():
                backup_dir = source.parent.parent / "Backups_integracao" / "banco_dados"
            else:
                backup_dir = source.parent / "backups_migracao"
            backup_dir.mkdir(parents=True, exist_ok=True)
            destination = backup_dir / (
                "antes_estado_lembrete_enviado_"
                f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            )
            backup_conn = sqlite3.connect(destination)
            try:
                read_conn.backup(backup_conn)
                backup_conn.commit()
                if backup_conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("A cópia de segurança da integração não ficou íntegra.")
            finally:
                backup_conn.close()
            return str(destination)
        finally:
            read_conn.close()

    def _backup_before_persistent_reminders_migration(self) -> Optional[str]:
        """Preserva o banco antes de recuperar lembretes ocultos ou restaurar datas."""
        source = Path(self.db_path).resolve()
        if not source.is_file() or not source.stat().st_size:
            return None
        read_conn = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        try:
            columns = {
                row[1] for row in read_conn.execute("PRAGMA table_info(external_events)")
            }
            required = {"active", "sent", "inactive_reason", "event_date", "source_event_date"}
            if not required.issubset(columns):
                return None
            recoverable = read_conn.execute(
                """SELECT 1 FROM external_events
                   WHERE active=0 AND (
                       inactive_reason='Quitado, detectado ou não mais elegível'
                       OR (sent=1 AND inactive_reason='Concluído manualmente e não mais elegível')
                   )
                   LIMIT 1"""
            ).fetchone()
            misdated = read_conn.execute(
                """SELECT 1 FROM external_events
                   WHERE active=1 AND sent=0 AND source_event_date IS NOT NULL
                     AND event_date<>CASE
                           WHEN strftime('%w',source_event_date)='0'
                           THEN date(source_event_date,'+1 day')
                           ELSE source_event_date
                         END
                   LIMIT 1"""
            ).fetchone()
            if recoverable is None and misdated is None:
                return None
            backup_dir = source.parent / "backups_migracao"
            backup_dir.mkdir(parents=True, exist_ok=True)
            destination = backup_dir / (
                "antes_lembretes_persistentes_"
                f"{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            )
            backup_conn = sqlite3.connect(destination)
            try:
                read_conn.backup(backup_conn)
                if backup_conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("A cópia de segurança dos lembretes não ficou íntegra.")
            finally:
                backup_conn.close()
            return str(destination)
        finally:
            read_conn.close()

    def _restore_persistent_external_events(self):
        """Recupera remoções automáticas sem alterar a conclusão dos lembretes."""
        now = datetime.now().isoformat(timespec="seconds")
        with self._get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """UPDATE external_events
                   SET active=1,inactive_reason=NULL,updated_at=?
                   WHERE active=0 AND (
                       inactive_reason='Quitado, detectado ou não mais elegível'
                       OR (sent=1 AND inactive_reason='Concluído manualmente e não mais elegível')
                   )""",
                (now,),
            )
            conn.execute(
                """UPDATE external_events
                   SET event_date=CASE
                           WHEN strftime('%w',source_event_date)='0'
                           THEN date(source_event_date,'+1 day')
                           ELSE source_event_date
                       END,
                       updated_at=?
                   WHERE active=1 AND sent=0 AND source_event_date IS NOT NULL
                     AND event_date<>CASE
                           WHEN strftime('%w',source_event_date)='0'
                           THEN date(source_event_date,'+1 day')
                           ELSE source_event_date
                         END""",
                (now,),
            )
            conn.commit()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # permite acessar colunas por nome
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self):
        """Cria as tabelas caso ainda não existam e popula categorias padrão."""
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    color TEXT NOT NULL DEFAULT '#5C6BC0'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    task_date TEXT NOT NULL,
                    recurrence_date TEXT,
                    created_at TEXT NOT NULL,
                    start_time TEXT,
                    end_time TEXT,
                    completed INTEGER NOT NULL DEFAULT 0,
                    completed_at TEXT,
                    priority TEXT DEFAULT 'normal',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    manual_order INTEGER NOT NULL DEFAULT 0,
                    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
                    recurrence TEXT NOT NULL DEFAULT 'none',
                    recurrence_days TEXT NOT NULL DEFAULT '',
                    recurrence_count INTEGER NOT NULL DEFAULT 0,
                    difficulty TEXT NOT NULL DEFAULT 'medium',
                    postpone_reason TEXT NOT NULL DEFAULT '',
                    parent_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS task_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    start_time TEXT,
                    end_time TEXT,
                    priority TEXT DEFAULT 'normal',
                    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
                    recurrence TEXT NOT NULL DEFAULT 'none',
                    recurrence_days TEXT NOT NULL DEFAULT '',
                    recurrence_count INTEGER NOT NULL DEFAULT 0,
                    difficulty TEXT NOT NULL DEFAULT 'medium'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS external_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_key TEXT NOT NULL,
                    source_type TEXT NOT NULL CHECK(source_type IN ('promise','installment')),
                    source_id INTEGER NOT NULL,
                    event_date TEXT NOT NULL,
                    source_event_date TEXT,
                    source_created_at TEXT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    client_name TEXT NOT NULL DEFAULT '',
                    erp_code TEXT NOT NULL DEFAULT '',
                    source_link_id INTEGER NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                    sent INTEGER NOT NULL DEFAULT 0 CHECK(sent IN (0,1)),
                    sent_at TEXT,
                    inactive_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    UNIQUE(source_key, source_type, source_id)
                )
                """
            )
            external_columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(external_events)").fetchall()
            }
            if "sent" not in external_columns:
                conn.execute(
                    """ALTER TABLE external_events ADD COLUMN
                       sent INTEGER NOT NULL DEFAULT 0 CHECK(sent IN (0,1))"""
                )
            if "sent_at" not in external_columns:
                conn.execute("ALTER TABLE external_events ADD COLUMN sent_at TEXT")
            if "source_event_date" not in external_columns:
                conn.execute("ALTER TABLE external_events ADD COLUMN source_event_date TEXT")
            if "source_created_at" not in external_columns:
                conn.execute("ALTER TABLE external_events ADD COLUMN source_created_at TEXT")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS external_sync_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_key TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('success','error')),
                    promises_active INTEGER NOT NULL DEFAULT 0,
                    installments_active INTEGER NOT NULL DEFAULT 0,
                    deactivated INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                """CREATE INDEX IF NOT EXISTS idx_external_events_calendar
                   ON external_events(active,event_date,source_type)"""
            )
            conn.execute(
                """CREATE INDEX IF NOT EXISTS idx_external_events_status
                   ON external_events(active,sent,event_date)"""
            )
            conn.commit()

            # --- Migração leve para bancos criados por versões anteriores ---
            # Caso o banco já exista de uma execução anterior do app, adiciona
            # as colunas funcionais que faltarem. ALTER TABLE ... ADD COLUMN é seguro em SQLite e
            # não afeta dados já existentes; cada coluna nova é preenchida
            # com seu valor padrão.
            existing_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
            }
            had_sort_order_initially = "sort_order" in existing_columns

            # --- Migração: tornar start_time/end_time opcionais ---
            # Em versões anteriores do app, essas colunas eram NOT NULL com
            # valor padrão ('09:00'/'10:00'). SQLite não permite remover a
            # restrição NOT NULL de uma coluna existente com ALTER TABLE, então
            # a técnica padrão é: criar uma tabela nova com o schema correto,
            # copiar todos os dados, apagar a antiga e renomear a nova.
            # Isso preserva os dados das tarefas e categorias vinculadas.
            start_time_info = next(
                (row for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
                 if row["name"] == "start_time"),
                None,
            )
            needs_nullable_migration = start_time_info is not None and start_time_info["notnull"] == 1

            if needs_nullable_migration:
                conn.execute(
                    """
                    CREATE TABLE tasks_new (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT NOT NULL,
                        description TEXT DEFAULT '',
                        task_date TEXT NOT NULL,
                        recurrence_date TEXT,
                        created_at TEXT NOT NULL,
                        start_time TEXT,
                        end_time TEXT,
                        completed INTEGER NOT NULL DEFAULT 0,
                        completed_at TEXT,
                        priority TEXT DEFAULT 'normal',
                        sort_order INTEGER NOT NULL DEFAULT 0,
                        manual_order INTEGER NOT NULL DEFAULT 0,
                        category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
                        is_running INTEGER NOT NULL DEFAULT 0,
                        accumulated_seconds REAL NOT NULL DEFAULT 0,
                        running_since TEXT,
                        recurrence TEXT NOT NULL DEFAULT 'none',
                        recurrence_days TEXT NOT NULL DEFAULT '',
                        recurrence_count INTEGER NOT NULL DEFAULT 0,
                        energy_level TEXT NOT NULL DEFAULT 'medium',
                        difficulty TEXT NOT NULL DEFAULT 'medium',
                        estimated_minutes INTEGER NOT NULL DEFAULT 0,
                        effort_level TEXT,
                        postpone_reason TEXT NOT NULL DEFAULT '',
                        parent_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL
                    )
                    """
                )
                # Copia somente as colunas que já existiam na tabela antiga.
                # As colunas antigas do cronômetro e de esforço são preservadas
                # nesta migração legada, mas não voltam a ser usadas pelo app.
                common_columns = [
                    c for c in [
                        "id", "title", "description", "task_date", "recurrence_date", "created_at",
                        "start_time", "end_time", "completed", "completed_at",
                        "priority", "sort_order", "manual_order", "category_id", "is_running",
                        "accumulated_seconds", "running_since", "recurrence", "recurrence_days",
                        "recurrence_count", "energy_level", "difficulty",
                        "estimated_minutes", "effort_level", "postpone_reason",
                        "parent_id",
                    ]
                    if c in existing_columns
                ]
                columns_sql = ", ".join(common_columns)
                conn.execute(
                    f"INSERT INTO tasks_new ({columns_sql}) SELECT {columns_sql} FROM tasks"
                )
                conn.execute("DROP TABLE tasks")
                conn.execute("ALTER TABLE tasks_new RENAME TO tasks")
                conn.commit()
                # Após a recriação, a tabela já está com o schema completo e
                # atualizado, então não há necessidade de rodar as migrações
                # de ADD COLUMN abaixo para esta execução.
                existing_columns = {
                    row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
                }

            # --- Migração leve para bancos criados por versões anteriores ---
            # Caso o banco já exista de uma execução anterior do app, adiciona as colunas
            # que faltarem. ALTER TABLE ... ADD COLUMN é seguro em SQLite e
            # não afeta dados já existentes; cada coluna nova é preenchida
            # com seu valor padrão.
            migrations = {
                "recurrence_date": "ALTER TABLE tasks ADD COLUMN recurrence_date TEXT",
                "start_time": "ALTER TABLE tasks ADD COLUMN start_time TEXT",
                "end_time": "ALTER TABLE tasks ADD COLUMN end_time TEXT",
                "sort_order": "ALTER TABLE tasks ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0",
                "manual_order": "ALTER TABLE tasks ADD COLUMN manual_order INTEGER NOT NULL DEFAULT 0",
                "recurrence": "ALTER TABLE tasks ADD COLUMN recurrence TEXT NOT NULL DEFAULT 'none'",
                "recurrence_days": "ALTER TABLE tasks ADD COLUMN recurrence_days TEXT NOT NULL DEFAULT ''",
                "recurrence_count": "ALTER TABLE tasks ADD COLUMN recurrence_count INTEGER NOT NULL DEFAULT 0",
                "difficulty": "ALTER TABLE tasks ADD COLUMN difficulty TEXT NOT NULL DEFAULT 'medium'",
                "postpone_reason": "ALTER TABLE tasks ADD COLUMN postpone_reason TEXT NOT NULL DEFAULT ''",
                # parent_id: liga uma ocorrência gerada automaticamente à tarefa
                # "mãe" que a originou (NULL para tarefas base/avulsas). Usado
                # para poder excluir com segurança apenas as ocorrências futuras
                # e ainda não concluídas de UMA recorrência específica quando o
                # usuário edita a tarefa base (ver delete_pending_children).
                "parent_id": "ALTER TABLE tasks ADD COLUMN parent_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL",
            }
            needs_sort_order_backfill = not had_sort_order_initially
            for column_name, ddl in migrations.items():
                if column_name not in existing_columns:
                    conn.execute(ddl)
            conn.commit()

            if needs_sort_order_backfill:
                dates = conn.execute("SELECT DISTINCT task_date FROM tasks").fetchall()
                for date_row in dates:
                    rows = conn.execute(
                        """
                        SELECT id
                        FROM tasks
                        WHERE task_date = ?
                        ORDER BY completed ASC, created_at ASC
                        """,
                        (date_row["task_date"],),
                    ).fetchall()
                    for index, task_row in enumerate(rows, start=1):
                        conn.execute(
                            "UPDATE tasks SET sort_order = ? WHERE id = ?",
                            (index * 10, task_row["id"]),
                        )
                conn.commit()

            # Se o banco vinha de uma versão anterior que usava
            # deadline_value/deadline_unit (esforço estimado em horas/dias),
            # convertemos esses valores em uma janela start_time/end_time
            # aproximada, usando o horário de criação da tarefa como início,
            # para que tarefas antigas não fiquem com horários sem sentido.
            if "deadline_value" in existing_columns and "deadline_unit" in existing_columns:
                old_rows = conn.execute(
                    "SELECT id, created_at, deadline_value, deadline_unit FROM tasks"
                ).fetchall()
                for row in old_rows:
                    try:
                        created = datetime.fromisoformat(row["created_at"])
                    except (ValueError, TypeError):
                        continue
                    value = row["deadline_value"] or 1.0
                    unit = row["deadline_unit"] or "hours"
                    if unit == "hours":
                        end_dt = created + timedelta(hours=value)
                    else:
                        end_dt = created + timedelta(hours=1)  # esforço em dias não cabe no mesmo dia
                    start_str = created.strftime("%H:%M")
                    end_str = end_dt.strftime("%H:%M")
                    if end_str <= start_str:
                        end_str = "23:59"
                    conn.execute(
                        "UPDATE tasks SET start_time = ?, end_time = ? WHERE id = ?",
                        (start_str, end_str, row["id"]),
                    )
                conn.commit()

            # Popula categorias padrão apenas se a tabela estiver vazia
            # (assim não duplica nada em execuções subsequentes).
            existing = conn.execute("SELECT COUNT(*) as c FROM categories").fetchone()
            if existing["c"] == 0:
                conn.executemany(
                    "INSERT INTO categories (name, color) VALUES (?, ?)",
                    DEFAULT_CATEGORIES,
                )
                conn.commit()

    # ---------------------------------------------------------------
    # CREATE - Tarefas
    # ---------------------------------------------------------------
    def add_task(
        self,
        title: str,
        description: str,
        task_date: str,
        start_time: Optional[str],
        end_time: Optional[str],
        priority: str = "normal",
        category_id: Optional[int] = None,
        recurrence: str = "none",
        recurrence_days: str = "",
        recurrence_count: int = 0,
        difficulty: str = "medium",
    ) -> int:
        """
        Insere uma nova tarefa e retorna o ID gerado.
        start_time/end_time podem ser None, representando uma tarefa
        "sem horário definido" — ela continua agendada para task_date,
        só não tem uma janela específica de horas.
        recurrence indica se esta tarefa deve gerar cópias futuras
        ('none' | 'daily' | 'weekly' | 'monthly').
        recurrence_days (só relevante quando recurrence == 'weekly') é uma
        string com os dias da semana selecionados, separados por vírgula
        (ex.: "mon,wed,fri").
        recurrence_count indica quantas ocorrências futuras serão geradas.
        """
        recurrence_date = task_date
        task_date = normalize_scheduled_date(task_date)
        created_at = datetime.now().isoformat(timespec="seconds")
        with self._get_connection() as conn:
            sort_order = self._next_sort_order(
                conn,
                task_date,
                prefer_top=bool(start_time and end_time),
            )
            cursor = conn.execute(
                """
                INSERT INTO tasks
                    (title, description, task_date, created_at,
                     start_time, end_time, completed, priority, sort_order, manual_order, category_id,
                     recurrence, recurrence_days, recurrence_count, difficulty, recurrence_date)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, 0, ?, ?, ?, ?, ?, ?)
                """,
                (title, description, task_date, created_at,
                 start_time, end_time, priority, sort_order, category_id,
                 recurrence, recurrence_days, recurrence_count, difficulty, recurrence_date),
            )
            task_id = cursor.lastrowid
            conn.commit()
            return task_id

    # Mapeia os códigos de dia da semana usados na UI para o valor
    # retornado por date.weekday() (Segunda=0 ... Domingo=6).
    _WEEKDAY_CODE_TO_INDEX = {
        "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
    }

    @classmethod
    def align_date_to_recurrence(
        cls, base_date: date, recurrence_type: str, recurrence_days: str = ""
    ) -> date:
        """
        Garante que a data da tarefa BASE seja consistente com a recorrência
        escolhida pelo usuário.

        Cenário do bug: usuário está vendo o dia 08 (Quarta) no calendário e
        cria uma tarefa recorrente semanal marcando apenas "Segunda" e
        "Sexta" — sem esta correção, a tarefa mãe ficaria salva na Quarta
        (dia que nem sequer está entre os selecionados), e só as filhas
        geradas apareceriam nos dias corretos.

        Só se aplica quando recurrence_type == "weekly" e há dias marcados
        em recurrence_days. Se a data informada já cai em um dos dias
        selecionados, ela é retornada sem alteração. Caso contrário, avança
        (shift) dia a dia até encontrar a próxima data (no máximo 7 dias à
        frente) cujo dia da semana esteja entre os selecionados.

        Para os demais casos (recurrence 'none'/'daily'/'monthly', ou
        'weekly' sem nenhum dia marcado — compatibilidade retroativa),
        a data é devolvida inalterada.
        """
        if recurrence_type != "weekly":
            return base_date

        selected_codes = {
            c.strip().lower() for c in recurrence_days.split(",") if c.strip()
        }
        selected_weekdays = {
            cls._WEEKDAY_CODE_TO_INDEX[c]
            for c in selected_codes
            if c in cls._WEEKDAY_CODE_TO_INDEX
        }
        if not selected_weekdays:
            return base_date

        if base_date.weekday() in selected_weekdays:
            return base_date

        for offset in range(1, 8):
            candidate = base_date + timedelta(days=offset)
            if candidate.weekday() in selected_weekdays:
                return candidate

        # Inalcançável na prática (7 dias cobrem toda a semana), mas mantém
        # a função total caso selected_weekdays contenha valores inválidos.
        return base_date

    def generate_recurring_tasks(
        self,
        base_task_id: int,
        recurrence_type: str,
        recurrence_days: str = "",
        recurrence_count: int = 0,
    ):
        """
        Gera as cópias futuras de uma tarefa recorrente a partir da tarefa
        original (base_task_id).

        Quantidade/critério de ocorrências geradas conforme o tipo:
          - "daily"   -> próximos N dias
          - "weekly"  -> próximas N ocorrências, apenas nos dias da semana
                         indicados em recurrence_days (ex.: "mon,wed,fri").
                         Se recurrence_days vier vazio (compatibilidade com
                         tarefas antigas, criadas antes desta opção existir),
                         repete no mesmo dia da semana da tarefa original —
                         comportamento equivalente ao anterior.
          - "monthly" -> próximos N meses (use calendar.monthrange para
                         evitar erros com dias como 31 de fevereiro)

        As tarefas filhas preservam recurrence/recurrence_days da tarefa
        base para manter o contexto da série. Elas não geram novas
        recorrências automaticamente porque a geração só é chamada pela UI
        ao criar/editar a tarefa-base.
        """
        with self._get_connection() as conn:
            row = conn.execute(
                self._TASK_SELECT + " WHERE tasks.id = ?",
                (base_task_id,),
            ).fetchone()
            if row is None:
                return
            base_task = self._row_to_task(row)

        base_date = date.fromisoformat(base_task.recurrence_date or base_task.task_date)
        occurrence_limit = recurrence_count or base_task.recurrence_count
        if occurrence_limit <= 0:
            occurrence_limit = 30 if recurrence_type == "daily" else 12

        new_dates: list = []
        if recurrence_type == "daily":
            for i in range(1, occurrence_limit + 1):
                new_dates.append(base_date + timedelta(days=i))
        elif recurrence_type == "weekly":
            selected_codes = {
                c.strip().lower() for c in recurrence_days.split(",") if c.strip()
            }
            selected_weekdays = {
                self._WEEKDAY_CODE_TO_INDEX[c]
                for c in selected_codes
                if c in self._WEEKDAY_CODE_TO_INDEX
            }
            if not selected_weekdays:
                # Compatibilidade: nenhum dia específico informado, repete
                # no mesmo dia da semana da tarefa original (comportamento
                # anterior à introdução desta opção).
                selected_weekdays = {base_date.weekday()}

            # Percorre dia a dia até alcançar a quantidade de ocorrências
            # pedida, incluindo apenas os dias da semana selecionados.
            day_offset = 1
            while len(new_dates) < occurrence_limit:
                candidate = base_date + timedelta(days=day_offset)
                if candidate.weekday() in selected_weekdays:
                    new_dates.append(candidate)
                day_offset += 1
        elif recurrence_type == "monthly":
            for i in range(1, occurrence_limit + 1):
                # Calcula o mês/ano de destino somando i meses ao mês base.
                total_month_index = base_date.month - 1 + i
                target_year = base_date.year + total_month_index // 12
                target_month = total_month_index % 12 + 1
                # calendar.monthrange evita erros com dias que não existem
                # em todos os meses (ex.: 31 de fevereiro), ajustando o dia
                # para o último dia válido do mês de destino quando preciso.
                last_day_of_target_month = calendar.monthrange(target_year, target_month)[1]
                target_day = min(base_date.day, last_day_of_target_month)
                new_dates.append(date(target_year, target_month, target_day))
        else:
            return

        with self._get_connection() as conn:
            created_at = datetime.now().isoformat(timespec="seconds")
            for occurrence_date in new_dates:
                nominal_date = occurrence_date.isoformat()
                occurrence_date_str = normalize_scheduled_date(nominal_date)
                sort_order = self._next_sort_order(
                    conn,
                    occurrence_date_str,
                    prefer_top=bool(base_task.start_time and base_task.end_time),
                )
                conn.execute(
                    """
                    INSERT INTO tasks
                        (title, description, task_date, created_at,
                         start_time, end_time, completed, priority, sort_order,
                         manual_order,
                         category_id, recurrence, recurrence_days,
                         recurrence_count, parent_id, difficulty, recurrence_date)
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        base_task.title,
                        base_task.description,
                        occurrence_date_str,
                        created_at,
                        base_task.start_time,
                        base_task.end_time,
                        base_task.priority,
                        sort_order,
                        base_task.category_id,
                        base_task.recurrence,
                        base_task.recurrence_days,
                        base_task.recurrence_count,
                        # parent_id aponta para a tarefa BASE (mãe) que originou
                        # esta ocorrência. Permite depois localizar e excluir só
                        # as ocorrências futuras pendentes de UMA recorrência
                        # específica quando ela é editada (delete_pending_children).
                        base_task_id,
                        base_task.difficulty,
                        nominal_date,
                    ),
                )
            conn.commit()

    def delete_pending_children(self, parent_task_id: int):
        """
        Exclui as ocorrências futuras já geradas de uma tarefa recorrente
        que AINDA NÃO foram concluídas (completed = 0).

        Deve ser chamado ANTES de regenerar as ocorrências de uma tarefa
        base quando sua recorrência (tipo e/ou dias da semana) é alterada
        durante a edição. Sem isso, a configuração antiga permanece no
        banco como tarefas "órfãs" e a nova configuração é simplesmente
        somada a ela, duplicando dias e deixando ocorrências no ar que
        não correspondem mais à recorrência atual da tarefa mãe.

        Ocorrências já concluídas (completed = 1) são preservadas
        propositalmente: elas fazem parte do histórico real do usuário
        e não devem
        desaparecer só porque a recorrência foi reconfigurada depois.
        """
        with self._get_connection() as conn:
            conn.execute(
                "DELETE FROM tasks WHERE parent_id = ? AND completed = 0",
                (parent_task_id,),
            )
            conn.commit()

    def delete_series_from_date(self, base_task_id: int, from_date: str):
        """
        Exclui a tarefa-base, se ela estiver dentro do período, e todas as
        ocorrências da mesma série a partir de from_date, inclusive.
        """
        with self._get_connection() as conn:
            conn.execute(
                """
                DELETE FROM tasks
                WHERE (id = ? OR parent_id = ?)
                  AND task_date >= ?
                """,
                (base_task_id, base_task_id, from_date),
            )
            conn.commit()

    # ---------------------------------------------------------------
    # SINCRONIZAÇÃO SOMENTE LEITURA - Auxiliar de Cobranças
    # ---------------------------------------------------------------
    def get_auxiliary_database_path(self) -> Optional[str]:
        """Usa a origem explícita ou o caminho padrão da instalação."""
        if self.auxiliary_override is not None:
            return str(self.auxiliary_override)
        configured = os.environ.get("AUXILIAR_COBRANCAS_DB", "").strip()
        if configured:
            return configured
        data_dir = os.environ.get("AUXILIAR_COBRANCAS_DADOS", "").strip()
        if data_dir:
            return str(Path(data_dir) / "crediario.db")
        saved = (self.get_setting("auxiliar_cobrancas_db_path", default="") or "").strip()
        return saved or (str(self.auxiliary_default) if self.auxiliary_default else None)

    @staticmethod
    def _read_auxiliary_events(
        source_path: str, today: str, *, promise_created_at: Optional[dict] = None
    ) -> list[dict]:
        """Lê uma fotografia consistente da origem em modo estritamente read-only."""
        reference_date = date.fromisoformat(today)
        # Na segunda, o vencimento original pode ser o domingo anterior.
        source_cutoff = reference_date - timedelta(days=1) if reference_date.weekday() == 0 else reference_date
        source = Path(source_path)
        if not source.is_file():
            raise FileNotFoundError(f"Banco do Auxiliar de Cobranças não encontrado: {source}")
        conn = connect_auxiliary_readonly(source)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA busy_timeout=3000")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise RuntimeError("O banco de origem não passou na verificação de integridade.")
            required = {
                "promessas_pagamento", "listagem_clientes", "clientes",
                "negociacoes", "negociacao_parcelas",
            }
            existing = {
                row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            missing = sorted(required - existing)
            if missing:
                raise RuntimeError(
                    "Banco de origem incompatível; tabelas ausentes: " + ", ".join(missing)
                )

            conn.execute("BEGIN")
            # Inclui o histórico para enriquecer lembretes já importados mesmo
            # quando a promessa deixou de ser elegível (vencida, paga etc.).
            timestamps = promise_created_at if promise_created_at is not None else {}
            promise_columns = {row[1] for row in conn.execute("PRAGMA table_info(promessas_pagamento)")}
            if "criado_em" in promise_columns:
                timestamps.update(
                    (row["id"], row["criado_em"])
                    for row in conn.execute("SELECT id,criado_em FROM promessas_pagamento")
                    if row["criado_em"]
                )
            events: list[dict] = []
            promises = conn.execute(
                """
                SELECT pp.id source_id,pp.data_prometida event_date,
                       COALESCE(pp.observacao,'') observation,
                       lc.id source_link_id,c.nome client_name,
                       COALESCE(c.codigo_erp,'') erp_code
                FROM promessas_pagamento pp
                JOIN listagem_clientes lc ON lc.id=pp.vinculo_id
                JOIN clientes c ON c.id=pp.cliente_id
                WHERE pp.status='aguardando'
                  AND COALESCE(pp.origem,'manual')='manual'
                  AND date(pp.data_prometida)>=date(?)
                  AND lc.status='em_aberto'
                  AND lc.pagamento_detectado_em IS NULL
                ORDER BY pp.data_prometida,pp.id
                """,
                (source_cutoff.isoformat(),),
            ).fetchall()
            for row in promises:
                detail = "Promessa informada manualmente no Auxiliar de Cobranças."
                if row["observation"].strip():
                    detail += f" Observação: {row['observation'].strip()}"
                events.append({
                    "source_type": "promise",
                    "source_created_at": timestamps.get(row["source_id"]),
                    "source_id": row["source_id"],
                    "event_date": row["event_date"],
                    "title": f"Cobrança • Promessa • {row['client_name']}",
                    "description": detail,
                    "client_name": row["client_name"],
                    "erp_code": row["erp_code"],
                    "source_link_id": row["source_link_id"],
                })

            installment_columns = {row[1] for row in conn.execute("PRAGMA table_info(negociacao_parcelas)")}
            scheduled_date = "NULLIF(np.agendado_para,'')" if "agendado_para" in installment_columns else "NULL"
            scheduled_note = "COALESCE(np.agendamento_observacao,'')" if "agendamento_observacao" in installment_columns else "''"
            event_date = f"COALESCE({scheduled_date},np.vencimento)"
            installments = conn.execute(
                f"""
                SELECT np.id source_id,{event_date} event_date,np.numero,
                       np.vencimento original_due_date,{scheduled_date} scheduled_date,
                       {scheduled_note} scheduled_note,
                       np.valor,n.quantidade_parcelas,lc.id source_link_id,
                       c.nome client_name,COALESCE(c.codigo_erp,'') erp_code
                FROM negociacao_parcelas np
                JOIN negociacoes n ON n.id=np.negociacao_id
                JOIN listagem_clientes lc ON lc.id=n.vinculo_id
                JOIN clientes c ON c.id=n.cliente_id
                WHERE np.status='aberta' AND n.status='ativa'
                  AND date({event_date})>=date(?)
                  AND ({scheduled_date} IS NOT NULL OR
                      (lc.status='em_aberto' AND np.pagamento_detectado_em IS NULL
                       AND lc.pagamento_detectado_em IS NULL))
                ORDER BY event_date,np.id
                """,
                (source_cutoff.isoformat(),),
            ).fetchall()
            for row in installments:
                value = f"{float(row['valor']):.2f}".replace(".", ",")
                detail = f"Parcela aberta de renegociação • R$ {value}."
                if row["scheduled_date"]:
                    scheduled = date.fromisoformat(row['scheduled_date']).strftime('%d/%m/%Y')
                    due = date.fromisoformat(row['original_due_date']).strftime('%d/%m/%Y')
                    detail += f" Pagamento agendado para {scheduled}. Vencimento original: {due}."
                    if row["scheduled_note"].strip():
                        detail += f" Observação: {row['scheduled_note'].strip()}"
                events.append({
                    "source_type": "installment",
                    "payment_scheduled": bool(row["scheduled_date"]),
                    "source_id": row["source_id"],
                    "event_date": row["event_date"],
                    "title": (
                        f"Cobrança • Parcela {row['numero']}/"
                        f"{row['quantidade_parcelas']} • {row['client_name']}"
                    ),
                    "description": detail,
                    "client_name": row["client_name"],
                    "erp_code": row["erp_code"],
                    "source_link_id": row["source_link_id"],
                })
            conn.rollback()
            for event in events:
                event["source_event_date"] = event["event_date"]
                event["event_date"] = normalize_scheduled_date(event["event_date"])
                if event["source_event_date"] != event["event_date"]:
                    original = date.fromisoformat(event["source_event_date"]).strftime("%d/%m/%Y")
                    event["description"] += f" Agendamento transferido de domingo ({original}) para segunda-feira."
            return [event for event in events if event["event_date"] >= today]
        finally:
            conn.close()

    def sync_auxiliary_events(
        self, source_path: Optional[str] = None, today: Optional[str] = None
    ) -> dict:
        """Sincroniza eventos em transação única sem escrever no banco de origem."""
        source_key = ""
        today = today or date.today().isoformat()
        started_at = datetime.now().isoformat(timespec="seconds")
        try:
            source_path = source_path or self.get_auxiliary_database_path()
            if not source_path:
                return {
                    "status": "unconfigured", "promises": 0, "installments": 0, "deactivated": 0,
                    "error": "Defina AUXILIAR_COBRANCAS_DB com o caminho do banco crediario.db.",
                }
            source_path = str(Path(source_path).expanduser().resolve())
            source_key = os.path.normcase(source_path)
            promise_created_at = {}
            events = self._read_auxiliary_events(
                source_path, today, promise_created_at=promise_created_at
            )
            now = datetime.now().isoformat(timespec="seconds")
            with self._get_connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                # Somente metadado: preserva datas, descrição e estado de envio.
                conn.executemany(
                    """UPDATE external_events SET source_created_at=?
                       WHERE source_key=? AND source_type='promise' AND source_id=?
                         AND (source_created_at IS NULL OR source_created_at='')""",
                    [(stamp, source_key, source_id)
                     for source_id, stamp in promise_created_at.items()],
                )
                all_existing = {
                    (row["source_type"], row["source_id"])
                    for row in conn.execute(
                        """SELECT source_type,source_id FROM external_events
                           WHERE source_key=?""",
                        (source_key,),
                    )
                }
                events = [
                    item for item in events
                    if item["event_date"] > today
                    or item.get("payment_scheduled", False)
                    or (item["event_date"] == today and item["source_event_date"] != item["event_date"])
                    or (item["source_type"], item["source_id"]) in all_existing
                ]
                # A ausência na origem não remove o histórico local, inclusive
                # os lembretes enviados. Mantém o campo do resultado para compatibilidade.
                deactivated = 0
                for item in events:
                    conn.execute(
                        """
                        INSERT INTO external_events(
                            source_key,source_type,source_id,event_date,title,description,
                            client_name,erp_code,source_link_id,active,sent,sent_at,
                            inactive_reason,created_at,updated_at,last_seen_at,source_event_date,
                            source_created_at
                        ) VALUES (?,?,?,?,?,?,?,?,?,1,0,NULL,NULL,?,?,?,?,?)
                        ON CONFLICT(source_key,source_type,source_id) DO UPDATE SET
                            sent=CASE WHEN external_events.source_event_date<>excluded.source_event_date
                                THEN 0 ELSE external_events.sent END,
                            sent_at=CASE WHEN external_events.source_event_date<>excluded.source_event_date
                                THEN NULL ELSE external_events.sent_at END,
                            event_date=excluded.event_date,title=excluded.title,
                            source_event_date=excluded.source_event_date,
                            source_created_at=COALESCE(external_events.source_created_at,excluded.source_created_at),
                            description=excluded.description,client_name=excluded.client_name,
                            erp_code=excluded.erp_code,source_link_id=excluded.source_link_id,
                            active=1,inactive_reason=NULL,updated_at=excluded.updated_at,
                            last_seen_at=excluded.last_seen_at
                        """,
                        (
                            source_key,item["source_type"],item["source_id"],
                            item["event_date"],item["title"],item["description"],
                            item["client_name"],item["erp_code"],item["source_link_id"],
                            now,now,now,item["source_event_date"],item.get("source_created_at"),
                        ),
                    )
                promise_count = sum(item["source_type"] == "promise" for item in events)
                installment_count = sum(item["source_type"] == "installment" for item in events)
                conn.execute(
                    """INSERT INTO external_sync_runs(
                           source_key,started_at,finished_at,status,promises_active,
                           installments_active,deactivated,error_message)
                       VALUES (?,?,?,'success',?,?,?,'')""",
                    (source_key,started_at,now,promise_count,installment_count,deactivated),
                )
                conn.commit()
            return {
                "status": "success", "promises": promise_count,
                "installments": installment_count, "deactivated": deactivated,
                "source_path": source_path,
            }
        except Exception as exc:
            finished_at = datetime.now().isoformat(timespec="seconds")
            try:
                with self._get_connection() as conn:
                    conn.execute(
                        """INSERT INTO external_sync_runs(
                               source_key,started_at,finished_at,status,error_message)
                           VALUES (?,?,?,'error',?)""",
                        (source_key,started_at,finished_at,str(exc)),
                    )
                    conn.commit()
            except sqlite3.Error:
                pass
            return {
                "status": "error", "error": str(exc), "source_path": source_path,
                "promises": 0, "installments": 0, "deactivated": 0,
            }

    def get_external_events_by_date(self, event_date: str) -> list[ExternalEvent]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT * FROM external_events
                   WHERE active=1 AND event_date=?
                   ORDER BY CASE source_type WHEN 'promise' THEN 0 ELSE 1 END,title,id""",
                (event_date,),
            ).fetchall()
        return [ExternalEvent(
            id=row["id"],source_type=row["source_type"],source_id=row["source_id"],
            event_date=row["event_date"],title=row["title"],description=row["description"],
            client_name=row["client_name"],erp_code=row["erp_code"],
            source_link_id=row["source_link_id"],active=bool(row["active"]),
            sent=bool(row["sent"]),sent_at=row["sent_at"],
            source_created_at=row["source_created_at"],
        ) for row in rows]

    def set_external_event_sent(self, event_id: int, sent: bool) -> bool:
        """Marca o lembrete localmente sem escrever no Auxiliar de Cobranças."""
        sent_at = datetime.now().isoformat(timespec="seconds") if sent else None
        with self._get_connection() as conn:
            updated = conn.execute(
                """UPDATE external_events SET sent=?,sent_at=?,updated_at=?
                   WHERE id=? AND active=1""",
                (1 if sent else 0,sent_at,datetime.now().isoformat(timespec="seconds"),event_id),
            )
            conn.commit()
        return updated.rowcount == 1

    def get_latest_external_sync(self) -> Optional[dict]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM external_sync_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    # ---------------------------------------------------------------
    # READ - Tarefas
    # ---------------------------------------------------------------
    # Query base com LEFT JOIN para trazer nome/cor da categoria junto
    # da tarefa em uma única consulta (evita N+1 queries na UI).
    _TASK_SELECT = """
        SELECT
            tasks.*,
            categories.name AS category_name,
            categories.color AS category_color
        FROM tasks
        LEFT JOIN categories ON categories.id = tasks.category_id
    """

    def get_tasks_by_date(self, task_date: str) -> list[Task]:
        """
        Retorna todas as tarefas de um dia específico, já ordenadas
        com pendentes primeiro (status=0) e concluídas no final
        (status=1), conforme requisito de UX da lista diária.
        """
        with self._get_connection() as conn:
            rows = conn.execute(
                self._TASK_SELECT + """
                WHERE tasks.task_date = ?
                ORDER BY
                    CASE
                        WHEN EXISTS (
                            SELECT 1 FROM tasks manual_tasks
                            WHERE manual_tasks.task_date = tasks.task_date
                              AND manual_tasks.manual_order = 1
                        )
                        THEN tasks.sort_order
                        ELSE 0
                    END ASC,
                    CASE
                        WHEN EXISTS (
                            SELECT 1 FROM tasks manual_tasks
                            WHERE manual_tasks.task_date = tasks.task_date
                              AND manual_tasks.manual_order = 1
                        )
                        THEN 0
                        ELSE tasks.completed
                    END ASC,
                    CASE
                        WHEN EXISTS (
                            SELECT 1 FROM tasks manual_tasks
                            WHERE manual_tasks.task_date = tasks.task_date
                              AND manual_tasks.manual_order = 1
                        )
                        THEN 0
                        WHEN tasks.start_time IS NOT NULL AND tasks.end_time IS NOT NULL
                        THEN 0
                        ELSE 1
                    END ASC,
                    CASE
                        WHEN tasks.start_time IS NOT NULL AND tasks.end_time IS NOT NULL
                        THEN tasks.start_time
                        ELSE '99:99'
                    END ASC,
                    tasks.completed ASC,
                    tasks.created_at ASC
                """,
                (task_date,),
            ).fetchall()
        return [self._row_to_task(r) for r in rows]

    def get_task_by_id(self, task_id: int) -> Optional[Task]:
        """Retorna uma tarefa pelo id, ou None se ela não existir."""
        with self._get_connection() as conn:
            row = conn.execute(
                self._TASK_SELECT + " WHERE tasks.id = ?",
                (task_id,),
            ).fetchone()
        return self._row_to_task(row) if row is not None else None

    def get_all_task_dates(self) -> set[str]:
        """
        Retorna o conjunto de todas as datas (strings 'YYYY-MM-DD') que
        possuem ao menos uma tarefa cadastrada. Usado pelo calendário
        para desenhar o indicador visual (ponto) nos dias com tarefas.
        """
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT task_date FROM tasks
                UNION
                SELECT event_date AS task_date
                FROM external_events
                WHERE active=1
            """).fetchall()
        return {r["task_date"] for r in rows}

    def get_pending_count_by_date(self) -> dict[str, int]:
        """
        Retorna {data: quantidade_de_pendentes}. Permite ao calendário
        diferenciar visualmente dias com tarefas pendentes vs. dias
        onde tudo já foi concluído.
        """
        with self._get_connection() as conn:
            task_rows = conn.execute(
                """
                SELECT task_date, COUNT(*) as pending_count
                FROM tasks
                WHERE completed = 0
                GROUP BY task_date
                """
            ).fetchall()
            event_rows = conn.execute(
                """SELECT event_date,COUNT(*) AS pending_count
                   FROM external_events
                   WHERE active=1 AND sent=0
                   GROUP BY event_date"""
            ).fetchall()
        counts = {r["task_date"]: r["pending_count"] for r in task_rows}
        for row in event_rows:
            counts[row["event_date"]] = counts.get(row["event_date"], 0) + row["pending_count"]
        return counts

    # ---------------------------------------------------------------
    # UPDATE - Tarefas
    # ---------------------------------------------------------------
    def toggle_complete(
        self,
        task_id: int,
        completed: bool,
    ):
        """Marca/desmarca uma tarefa como concluída, atualizando o timestamp."""
        completed_at = datetime.now().isoformat(timespec="seconds") if completed else None
        with self._get_connection() as conn:
            if not completed:
                conn.execute(
                    """UPDATE tasks SET recurrence_date=COALESCE(recurrence_date,task_date),
                           task_date=date(task_date,'+1 day')
                       WHERE id=? AND strftime('%w',task_date)='0'""",
                    (task_id,),
                )
            conn.execute(
                """
                UPDATE tasks
                SET completed = ?, completed_at = ?
                WHERE id = ?
                """,
                (1 if completed else 0, completed_at, task_id),
            )
            conn.commit()

    def update_task_order(self, task_ids: list[int]):
        """Persiste a ordem manual dos cards na lista do dia."""
        with self._get_connection() as conn:
            for index, task_id in enumerate(task_ids, start=1):
                conn.execute(
                    "UPDATE tasks SET sort_order = ?, manual_order = 1 WHERE id = ?",
                    (index * 10, task_id),
                )
            conn.commit()

    def postpone_task_with_reason(self, task_id: int, new_task_date: str, reason: str = ""):
        """Move uma tarefa para outra data registrando o motivo do adiamento."""
        recurrence_date = new_task_date
        new_task_date = normalize_scheduled_date(new_task_date)
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT start_time, end_time FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if row is None:
                return

            sort_order = self._next_sort_order(
                conn,
                new_task_date,
                prefer_top=bool(row["start_time"] and row["end_time"]),
            )
            conn.execute(
                """
                UPDATE tasks
                SET task_date = ?, sort_order = ?, manual_order = 0,
                    postpone_reason = ?, recurrence_date = ?
                WHERE id = ?
                """,
                (new_task_date, sort_order, reason.strip(), recurrence_date, task_id),
            )
            conn.commit()

    def update_task(
        self,
        task_id: int,
        title: str,
        description: str,
        task_date: str,
        start_time: Optional[str],
        end_time: Optional[str],
        priority: str = "normal",
        category_id: Optional[int] = None,
        recurrence: str = "none",
        recurrence_days: str = "",
        recurrence_count: int = 0,
        difficulty: str = "medium",
    ):
        with self._get_connection() as conn:
            previous = conn.execute(
                "SELECT task_date,recurrence_date,recurrence,recurrence_days,completed FROM tasks WHERE id=?", (task_id,)
            ).fetchone()
            recurrence_date = task_date
            if (previous and task_date == previous["task_date"]
                    and recurrence == previous["recurrence"]
                    and recurrence_days == previous["recurrence_days"]):
                recurrence_date = previous["recurrence_date"] or task_date
            if not (previous and previous["completed"] and task_date == previous["task_date"]):
                task_date = normalize_scheduled_date(task_date)
            conn.execute(
                """
                UPDATE tasks
                SET title = ?, description = ?, task_date = ?, start_time = ?,
                    end_time = ?, priority = ?, category_id = ?,
                    recurrence = ?, recurrence_days = ?, recurrence_count = ?,
                    difficulty = ?, recurrence_date = ?
                WHERE id = ?
                """,
                (title, description, task_date, start_time, end_time,
                 priority, category_id, recurrence, recurrence_days,
                 recurrence_count, difficulty, recurrence_date, task_id),
            )
            conn.commit()

    # ---------------------------------------------------------------
    # DELETE - Tarefas
    # ---------------------------------------------------------------
    def delete_task(self, task_id: int):
        with self._get_connection() as conn:
            task = conn.execute(
                "SELECT recurrence, parent_id FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if (
                task is not None
                and task["parent_id"] is None
                and task["recurrence"] != "none"
            ):
                promoted = conn.execute(
                    """
                    SELECT id
                    FROM tasks
                    WHERE parent_id = ?
                    ORDER BY task_date ASC, id ASC
                    LIMIT 1
                    """,
                    (task_id,),
                ).fetchone()
                if promoted is not None:
                    promoted_id = promoted["id"]
                    conn.execute(
                        "UPDATE tasks SET parent_id = NULL WHERE id = ?",
                        (promoted_id,),
                    )
                    conn.execute(
                        """
                        UPDATE tasks
                        SET parent_id = ?
                        WHERE parent_id = ? AND id <> ?
                        """,
                        (promoted_id, task_id, promoted_id),
                    )
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.commit()

    # ---------------------------------------------------------------
    # CATEGORIAS - CRUD completo (criadas/editadas livremente pelo usuário)
    # ---------------------------------------------------------------
    def add_category(self, name: str, color: str) -> int:
        """Cria uma nova categoria. Lança sqlite3.IntegrityError se o nome já existir."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "INSERT INTO categories (name, color) VALUES (?, ?)",
                (name.strip(), color),
            )
            conn.commit()
            return cursor.lastrowid

    def get_all_categories(self) -> list[Category]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM categories ORDER BY name ASC").fetchall()
        return [Category(id=r["id"], name=r["name"], color=r["color"]) for r in rows]

    def update_category(self, category_id: int, name: str, color: str):
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE categories SET name = ?, color = ? WHERE id = ?",
                (name.strip(), color, category_id),
            )
            conn.commit()

    def delete_category(self, category_id: int):
        """
        Exclui a categoria. Graças ao 'ON DELETE SET NULL' no schema,
        tarefas que usavam essa categoria simplesmente ficam sem categoria
        (não são excluídas).
        """
        with self._get_connection() as conn:
            conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
            conn.commit()

    # ---------------------------------------------------------------
    # CONSULTAS DE PRODUTIVIDADE
    # ---------------------------------------------------------------
    def get_tasks_between(self, start_date: str, end_date: str) -> list[Task]:
        with self._get_connection() as conn:
            rows = conn.execute(
                self._TASK_SELECT + """
                WHERE tasks.task_date BETWEEN ? AND ?
                ORDER BY tasks.task_date ASC, tasks.completed ASC, tasks.start_time ASC, tasks.created_at ASC
                """,
                (start_date, end_date),
            ).fetchall()
        return [self._row_to_task(r) for r in rows]

    # ---------------------------------------------------------------
    # SETTINGS - armazenamento chave/valor genérico (ex.: tema atual)
    # ---------------------------------------------------------------
    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str):
        """Insere ou atualiza uma preferência (upsert)."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
            conn.commit()

    # ---------------------------------------------------------------
    # Helpers internos
    # ---------------------------------------------------------------
    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            title=row["title"],
            description=row["description"] or "",
            task_date=row["task_date"],
            created_at=row["created_at"],
            start_time=row["start_time"],
            end_time=row["end_time"],
            completed=bool(row["completed"]),
            completed_at=row["completed_at"],
            priority=row["priority"] or "normal",
            sort_order=row["sort_order"] if "sort_order" in row.keys() else 0,
            manual_order=bool(row["manual_order"]) if "manual_order" in row.keys() else False,
            category_id=row["category_id"],
            recurrence=row["recurrence"] or "none",
            recurrence_days=row["recurrence_days"] or "",
            recurrence_count=row["recurrence_count"] if "recurrence_count" in row.keys() else 0,
            difficulty=row["difficulty"] if "difficulty" in row.keys() else "medium",
            postpone_reason=row["postpone_reason"] if "postpone_reason" in row.keys() else "",
            category_name=row["category_name"],
            category_color=row["category_color"],
            parent_id=row["parent_id"] if "parent_id" in row.keys() else None,
            recurrence_date=row["recurrence_date"],
        )

    @staticmethod
    def _next_sort_order(
        conn: sqlite3.Connection, task_date: str, prefer_top: bool = False
    ) -> int:
        manual_row = conn.execute(
            "SELECT COUNT(*) AS c FROM tasks WHERE task_date = ? AND manual_order = 1",
            (task_date,),
        ).fetchone()
        has_manual_order = (manual_row["c"] or 0) > 0

        if prefer_top and has_manual_order:
            row = conn.execute(
                "SELECT COALESCE(MIN(sort_order), 10) AS min_order FROM tasks WHERE task_date = ?",
                (task_date,),
            ).fetchone()
            return (row["min_order"] or 10) - 10

        row = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS max_order FROM tasks WHERE task_date = ?",
            (task_date,),
        ).fetchone()
        return (row["max_order"] or 0) + 10
