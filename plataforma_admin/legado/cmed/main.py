"""Consulta CMED - aplicação PySide6 executada sem console pelo pythonw.exe."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PYTHONW = ROOT / ".venv" / "Scripts" / "pythonw.exe"
if ("--import-base" not in sys.argv and
        os.environ.get("CONSULTA_CMED_NO_RELAUNCH") != "1" and PYTHONW.is_file()):
    try:
        inside = Path(sys.executable).resolve() == PYTHONW.resolve()
    except OSError:
        inside = False
    if not inside:
        subprocess.Popen([str(PYTHONW), str(Path(__file__).resolve())], cwd=str(ROOT),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), close_fds=True)
        raise SystemExit(0)

os.chdir(ROOT)

from openpyxl import load_workbook
from PySide6.QtCore import QCoreApplication, QSettings, QThread, Signal, Qt
from PySide6.QtGui import QColor, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)


BASE_DB = ROOT / "base" / "app.db"
ICON = ROOT / "Consulta CMED.ico"
PRODUCT_COLUMNS = """id INTEGER PRIMARY KEY, substance TEXT, laboratory TEXT,
ggrem_code TEXT, ms_registration TEXT, ean1 TEXT, ean2 TEXT, ean3 TEXT,
product_name TEXT, presentation TEXT, therapeutic_class TEXT, product_type TEXT,
price_regime TEXT, prices_json TEXT NOT NULL DEFAULT '{}', hospital_restriction TEXT,
cap TEXT, icms_zero TEXT, tax_credit_list TEXT, commercialization TEXT, stripe TEXT,
source_file TEXT, imported_at TEXT, cnpj TEXT, ms_registration_normalized TEXT,
confaz_87 TEXT, appeal_analysis TEXT, commercial_destination TEXT"""


def data_root() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ConsultaCMED"
    for name in ("data", "backups", "imports", "logs", "temp", "cache"):
        (base / name).mkdir(parents=True, exist_ok=True)
    return base


def database_path() -> Path:
    target = data_root() / "data" / "app.db"
    if not target.exists() and BASE_DB.exists():
        shutil.copy2(BASE_DB, target)
    initialize_database(target)
    return target


def connect(path: Path | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(path or database_path(), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON"); con.execute("PRAGMA journal_mode=WAL")
    return con


def initialize_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    try:
        for table in ("pmc_products", "pmvg_products"):
            con.execute(f"CREATE TABLE IF NOT EXISTS {table} ({PRODUCT_COLUMNS})")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS product_barcodes(id INTEGER PRIMARY KEY, source_type TEXT,
            source_record_id INTEGER, barcode TEXT, matched_field TEXT);
        CREATE INDEX IF NOT EXISTS idx_barcodes ON product_barcodes(barcode,source_type);
        CREATE INDEX IF NOT EXISTS idx_pmc_ggrem ON pmc_products(ggrem_code);
        CREATE INDEX IF NOT EXISTS idx_pmvg_ggrem ON pmvg_products(ggrem_code);
        CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY,table_type TEXT,source_filename TEXT,
            source_file_hash TEXT,publication_text TEXT,imported_at TEXT,record_count INTEGER,success INTEGER);
        CREATE TABLE IF NOT EXISTS cleanup_history(id INTEGER PRIMARY KEY,executed_at TEXT,cleanup_type TEXT,
            removed_file_count INTEGER,reclaimed_bytes INTEGER,failed_file_count INTEGER);
        CREATE TABLE IF NOT EXISTS search_history(id INTEGER PRIMARY KEY,barcode TEXT NOT NULL,
            product_name TEXT,presentation TEXT,searched_at TEXT NOT NULL,pmc TEXT,pmvg TEXT);
        """)
        con.commit()
    finally:
        con.close()


def norm_header(value) -> str:
    text = " ".join(str(value or "").replace("\xa0", " ").replace("\n", " ").split()).upper()
    text = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    text = re.sub(r"\s+%", "%", text)
    if text.startswith("TIPO DE PRODUTO"): return "TIPO DE PRODUTO"
    if text.startswith("COMERCIALIZACAO"): return "COMERCIALIZACAO"
    if text.startswith("DESTINACAO COMERCIAL"): return "DESTINACAO COMERCIAL"
    return {"REGISTRO MS": "REGISTRO", "LABORATORIO DETENTOR DO REGISTRO": "LABORATORIO"}.get(text, text)


def barcode(value) -> str | None:
    if value is None or isinstance(value, bool): return None
    text = str(int(value)) if isinstance(value, float) and value.is_integer() else str(value).strip()
    if text.lower() in {"", "-", "none", "nan"}: return None
    text = re.sub(r"\.0+$", "", text); digits = re.sub(r"\D", "", text)
    return digits if 8 <= len(digits) <= 14 else None


def normalize_search_text(value) -> str:
    """Normaliza texto para que a pesquisa ignore maiúsculas e acentos."""
    text = " ".join(str(value or "").split()).casefold()
    return "".join(
        char for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )


def price(value) -> Decimal | None:
    if value is None or isinstance(value, bool): return None
    if isinstance(value, (int, float, Decimal)):
        try: return Decimal(str(value))
        except InvalidOperation: return None
    text = str(value).upper().replace("R$", "").replace("*", "").replace(" ", "")
    if text in {"", "-", "AR", "NAN", "NONE"}: return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    elif "," in text: text = text.replace(".", "").replace(",", ".")
    try: return Decimal(text)
    except InvalidOperation: return None


def price_key(header: str, kind: str) -> str | None:
    header = norm_header(header)
    if header in {f"{kind} SEM IMPOSTO", f"{kind} SEM IMPOSTOS"}:
        return f"{kind}_SEM_IMPOSTOS"
    match = re.fullmatch(rf"{re.escape(kind)}\s+(\d+(?:[,.]\d+)?)\s*%?(?:\s+(ALC))?", header)
    if not match: return None
    rate = Decimal(match.group(1).replace(",", "."))
    if not 0 <= rate <= 100: return None
    rate = format(rate.normalize(), "f").replace(".", "_")
    return f"{kind}_{rate}" + ("_ALC" if match.group(2) else "")


def inspect_sheet(path: Path, kind: str):
    kind = kind.upper()
    if kind not in {"PMC", "PMVG"}: raise ValueError("Tipo de tabela inválido: use PMC ou PMVG.")
    wb = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    required = {"SUBSTANCIA", "LABORATORIO", "CODIGO GGREM", "REGISTRO", "EAN 1", "PRODUTO", "APRESENTACAO"}
    errors = []
    try:
        for ws in wb.worksheets:
            # Algumas exportações informam dimensões menores ou maiores que os dados.
            ws.reset_dimensions()
            intro = []
            for number, row in enumerate(ws.iter_rows(values_only=True), 1):
                headers = tuple(norm_header(v) for v in row)
                while headers and not headers[-1]: headers = headers[:-1]
                if len(required.intersection(headers)) >= 5:
                    missing = required.difference(headers)
                    if missing:
                        errors.append("Colunas ausentes: " + ", ".join(sorted(missing)))
                        break
                    keys = [key for h in headers if (key := price_key(h, kind))]
                    if not keys:
                        errors.append(f"Colunas de preço {kind} ausentes ou não reconhecidas. Confira a tabela selecionada.")
                        break
                    if len(keys) != len(set(keys)):
                        errors.append(f"Colunas de preço {kind} duplicadas.")
                        break
                    publication = next((x for x in intro if "PUBLICAD" in norm_header(x)), "")
                    return ws.title, number, headers, publication
                intro.extend(str(v) for v in row if v)
    finally: wb.close()
    raise ValueError(errors[0] if errors else "Cabeçalho CMED não localizado.")


def import_sheet(source: Path, kind: str, db: Path, progress=lambda p, s: None) -> int:
    kind = kind.upper(); source = Path(source)
    if source.suffix.lower() != ".xlsx": raise ValueError("Selecione um arquivo XLSX.")
    progress(5, "Validando arquivo"); sheet, header_row, headers, publication = inspect_sheet(source, kind)
    digest = hashlib.sha256(source.read_bytes()).hexdigest(); imported = datetime.now().isoformat(timespec="seconds")
    table = f"{kind.lower()}_products"; stage = f"{table}_staging"; bstage = f"{kind.lower()}_barcodes_staging"
    fields = ["substance","laboratory","ggrem_code","ms_registration","ean1","ean2","ean3","product_name",
              "presentation","therapeutic_class","product_type","price_regime","prices_json","hospital_restriction",
              "cap","icms_zero","tax_credit_list","commercialization","stripe","source_file","imported_at"]
    mapping = {"SUBSTANCIA":"substance","LABORATORIO":"laboratory","CODIGO GGREM":"ggrem_code",
        "REGISTRO":"ms_registration","PRODUTO":"product_name","APRESENTACAO":"presentation",
        "CLASSE TERAPEUTICA":"therapeutic_class","TIPO DE PRODUTO":"product_type","REGIME DE PRECO":"price_regime",
        "RESTRICAO HOSPITALAR":"hospital_restriction","CAP":"cap","ICMS 0%":"icms_zero",
        "LISTA DE CONCESSAO DE CREDITO TRIBUTARIO (PIS/COFINS)":"tax_credit_list",
        "COMERCIALIZACAO":"commercialization","TARJA":"stripe",
        "CNPJ":"cnpj", "CONFAZ 87":"confaz_87", "ANALISE RECURSAL":"appeal_analysis",
        "DESTINACAO COMERCIAL":"commercial_destination"}
    # O layout é o mesmo em todas as linhas: normalize e mapeie as colunas uma vez.
    text_columns = [(i, mapping[h]) for i, h in enumerate(headers) if h in mapping]
    ean_columns = [(i, f"ean{n}") for i, h in enumerate(headers)
                   for n in range(1, 4) if h == f"EAN {n}"]
    price_columns = [(i, key) for i, h in enumerate(headers) if (key := price_key(h, kind))]
    con = connect(db); count = 0
    try:
        # Bancos de versões anteriores podem ter mais campos e outra ordem física.
        # Grave somente por nome, incluindo os metadados disponíveis no destino.
        target_columns = {row["name"] for row in con.execute(f"PRAGMA table_info({table})")}
        fields += [f for f in ("cnpj", "ms_registration_normalized", "confaz_87",
                              "appeal_analysis", "commercial_destination") if f in target_columns]
        con.execute(f"CREATE TEMP TABLE {stage} ({PRODUCT_COLUMNS})")
        con.execute(f"CREATE TEMP TABLE {bstage}(source_record_id INTEGER,barcode TEXT,matched_field TEXT)")
        wb = load_workbook(source, read_only=True, data_only=True, keep_links=False); ws = wb[sheet]
        sql = f"INSERT INTO {stage}({','.join(fields)}) VALUES({','.join('?' for _ in fields)})"
        try:
            total = max(1, (ws.max_row or header_row + 1) - header_row)
            ws.reset_dimensions()
            progress(20, f"Lendo tabela {kind}")
            for line, values in enumerate(ws.iter_rows(min_row=header_row+1, max_col=len(headers), values_only=True), 1):
                if not any(v not in (None, "") for v in values): continue
                record = {f:"" for f in fields}
                for i, f in text_columns: record[f] = " ".join(str(values[i] if values[i] is not None else "").split())
                record["ms_registration_normalized"] = re.sub(r"\D", "", record["ms_registration"])
                for i, f in ean_columns: record[f] = barcode(values[i])
                prices = {}
                for i, key in price_columns:
                    parsed = price(values[i]); prices[key] = str(parsed) if parsed is not None else None
                record["prices_json"] = json.dumps(prices, separators=(",", ":")); record["source_file"] = source.name; record["imported_at"] = imported
                if not record["product_name"] and not any(record[f"ean{i}"] for i in range(1,4)): continue
                cur = con.execute(sql, tuple(record[f] for f in fields))
                for i in range(1,4):
                    if record[f"ean{i}"]: con.execute(f"INSERT INTO {bstage} VALUES(?,?,?)", (cur.lastrowid,record[f"ean{i}"],f"EAN {i}"))
                count += 1
                if count % 1000 == 0: progress(min(80,20+int(60*line/total)),f"Importando {count} registros")
        finally: wb.close()
        if not count: raise ValueError("Nenhum registro válido.")
        con.commit()
        backup_dir = db.parent.parent / "backups"; backup_dir.mkdir(exist_ok=True)
        if db.exists():
            backup = backup_dir / f"pre_importacao_{kind}_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            dst = sqlite3.connect(backup)
            try: con.backup(dst)
            finally: dst.close()
        progress(85,"Substituição transacional"); con.execute("BEGIN IMMEDIATE")
        columns = ",".join(["id"] + fields)
        con.execute(f"DELETE FROM {table}"); con.execute(f"INSERT INTO {table}({columns}) SELECT {columns} FROM {stage}")
        con.execute("DELETE FROM product_barcodes WHERE source_type=?",(kind,))
        con.execute(f"INSERT INTO product_barcodes(source_type,source_record_id,barcode,matched_field) SELECT ?,source_record_id,barcode,matched_field FROM {bstage}",(kind,))
        con.execute("INSERT INTO imports(table_type,source_filename,source_file_hash,publication_text,imported_at,record_count,success) VALUES(?,?,?,?,?,?,1)",(kind,source.name,digest,publication,imported,count))
        con.execute(f"DROP TABLE {stage}"); con.execute(f"DROP TABLE {bstage}"); con.commit(); progress(100,"Concluído")
        return count
    except Exception:
        con.rollback(); raise
    finally: con.close()


def resolved_price(row, kind: str, rate: Decimal):
    prices = json.loads(row["prices_json"] or "{}"); warning = ""
    use_alc = (row["tax_credit_list"] or "").strip().upper() in {"POSITIVA","SIM"}
    effective = Decimal("0") if (row["icms_zero"] or "").strip().upper() == "SIM" and prices.get(f"{kind}_0") else rate
    key = f"{kind}_{format(effective.normalize(),'f').replace('.', '_')}" + ("_ALC" if use_alc else "")
    value = prices.get(key)
    if value is None and use_alc:
        key = key.removesuffix("_ALC"); value = prices.get(key); warning = "Coluna ALC vazia; usada coluna normal."
    return (Decimal(value) if value is not None else None), key, warning


def search_product(code: str):
    code = barcode(code)
    if not code: raise ValueError("Informe um código entre 8 e 14 dígitos.")
    con = connect(); results = {}
    try:
        for kind in ("PMC","PMVG"):
            table = f"{kind.lower()}_products"
            rows = con.execute(f"SELECT p.*,b.matched_field FROM product_barcodes b JOIN {table} p ON p.id=b.source_record_id WHERE b.source_type=? AND b.barcode=?",(kind,code)).fetchall()
            results[kind] = rows
    finally: con.close()
    return code, results


def search_products_by_name(name: str, path: Path | None = None, limit: int = 50):
    query = normalize_search_text(name)
    if len(query) < 2:
        raise ValueError("Informe pelo menos 2 caracteres da descrição ou do princípio ativo.")

    con = connect(path); groups = {}
    con.create_function("search_norm", 1, normalize_search_text, deterministic=True)
    try:
        for kind in ("PMC", "PMVG"):
            table = f"{kind.lower()}_products"
            rows = con.execute(
                f"SELECT *, CASE "
                "WHEN instr(search_norm(product_name), ?) > 0 THEN 0 "
                "ELSE 1 END AS search_priority "
                f"FROM {table} "
                "WHERE instr(search_norm(product_name), ?) > 0 "
                "OR instr(search_norm(substance), ?) > 0 "
                "ORDER BY search_priority, product_name, presentation LIMIT ?",
                (query, query, query, max(limit * 4, limit)),
            ).fetchall()
            for row in rows:
                ggrem = normalize_search_text(row["ggrem_code"])
                key = (("ggrem", ggrem) if ggrem else (
                    "product",
                    normalize_search_text(row["ms_registration"]),
                    normalize_search_text(row["product_name"]),
                    normalize_search_text(row["presentation"]),
                ))
                group = groups.setdefault(
                    key,
                    {"PMC": None, "PMVG": None, "search_priority": row["search_priority"]},
                )
                group["search_priority"] = min(group["search_priority"], row["search_priority"])
                if group[kind] is None:
                    group[kind] = row
    finally:
        con.close()

    def sort_key(group):
        row = group["PMC"] or group["PMVG"]
        product_name = normalize_search_text(row["product_name"])
        return (group["search_priority"], product_name != query,
                not product_name.startswith(query), product_name,
                normalize_search_text(row["presentation"]))

    return sorted(groups.values(), key=sort_key)[:limit]


STATES = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()


def save_tax_settings(uf, rate):
    settings = QSettings()
    settings.setValue("uf", uf)
    settings.setValue("icms", rate)
    settings.setValue("configurado", True)


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Configurações"); self.setMinimumWidth(420); s=QSettings()
        form=QFormLayout(self); self.uf=QComboBox(); self.uf.addItems(STATES); self.uf.setCurrentText(s.value("uf","SP"))
        self.rate=QDoubleSpinBox(); self.rate.setRange(0,30); self.rate.setDecimals(1); self.rate.setSuffix(" %"); self.rate.setValue(float(s.value("icms",18)))
        form.addRow("UF",self.uf); form.addRow("ICMS",self.rate)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); form.addRow(buttons)
    def accept(self):
        save_tax_settings(self.uf.currentText(), self.rate.value())
        super().accept()


class ImportThread(QThread):
    update=Signal(int,str); done=Signal(str,int); failed=Signal(str)
    def __init__(self,path,kind): super().__init__(); self.path=path; self.kind=kind
    def run(self):
        try: self.done.emit(self.kind,import_sheet(self.path,self.kind,database_path(),lambda p,s:self.update.emit(p,s)))
        except Exception as exc: self.failed.emit(str(exc))


class TablesDialog(QDialog):
    changed=Signal()
    def __init__(self,parent=None):
        super().__init__(parent); self.setWindowTitle("Gerenciar tabelas"); self.resize(600,300); self.threads=[]; layout=QVBoxLayout(self); self.labels={}; self.import_buttons=[]
        for kind in ("PMC","PMVG"):
            box=QGroupBox(f"Tabela {kind}"); row=QHBoxLayout(box); label=QLabel(); self.labels[kind]=label; button=QPushButton(f"Atualizar {kind}"); button.clicked.connect(lambda checked=False,k=kind:self.choose(k)); row.addWidget(label,1); row.addWidget(button); layout.addWidget(box)
            label.setWordWrap(True); button.setToolTip(f"Importar a planilha XLSX de preços {kind}")
            self.import_buttons.append(button)
        self.progress=QProgressBar(); self.status=QLabel(); layout.addWidget(self.progress); layout.addWidget(self.status); self.refresh()
    def refresh(self):
        for kind, summary in import_summaries().items():
            self.labels[kind].setText(summary)
    def choose(self,kind):
        if self.threads: return
        name,_=QFileDialog.getOpenFileName(self,f"Selecionar {kind}",str(ROOT),"Planilha XLSX (*.xlsx)")
        if not name:return
        self.progress.setValue(0); self.status.setText(f"Preparando importação {kind}…")
        for button in self.import_buttons: button.setEnabled(False)
        thread=ImportThread(Path(name),kind); thread.update.connect(lambda p,s:(self.progress.setValue(p),self.status.setText(s))); thread.done.connect(self.finished_import); thread.failed.connect(self.failed_import); self.threads.append(thread); thread.finished.connect(self.release_import); thread.start()
    def release_import(self):
        thread = self.sender()
        self.threads.remove(thread); thread.deleteLater()
        for button in self.import_buttons: button.setEnabled(not self.threads)
    def failed_import(self, error):
        self.status.setText("Importação não concluída. Confira o arquivo selecionado.")
        QMessageBox.critical(self,"Importação",error)
    def reject(self):
        if self.threads:
            self.status.setText("Aguarde a conclusão da importação para fechar.")
            return
        super().reject()
    def closeEvent(self, event):
        if self.threads:
            self.status.setText("Aguarde a conclusão da importação para fechar.")
            event.ignore()
        else:
            super().closeEvent(event)
    def finished_import(self,kind,count): self.refresh(); self.changed.emit(); QMessageBox.information(self,"Concluído",f"{kind}: {count} registros importados.")


def size_text(value):
    value=float(value)
    for unit in ("B","KB","MB","GB"):
        if value<1024:return f"{value:.1f} {unit}"
        value/=1024
    return f"{value:.1f} TB"


def directory_size(path):
    total=0
    for root,dirs,files in os.walk(path,followlinks=False):
        dirs[:]=[d for d in dirs if not (Path(root)/d).is_symlink()]
        for f in files:
            try: total+=(Path(root)/f).stat().st_size
            except OSError: pass
    return total


def import_summaries():
    con = connect()
    try:
        result = {}
        for kind in ("PMC", "PMVG"):
            row = con.execute("SELECT source_filename,imported_at FROM imports WHERE table_type=? ORDER BY id DESC LIMIT 1",
                              (kind,)).fetchone()
            count = con.execute(f"SELECT COUNT(*) FROM {kind.lower()}_products").fetchone()[0]
            result[kind] = f"{count} registros" + (f" · {row['source_filename']} · {row['imported_at']}" if row else "")
        return result
    finally:
        con.close()


def storage_summary():
    root = data_root()
    categories = (("Banco", "data"), ("Backups", "backups"), ("Planilhas", "imports"), ("Logs", "logs"),
                  ("Temporários", "temp"), ("Cache", "cache"))
    sizes = [(label, directory_size(root / folder)) for label, folder in categories]
    usage = shutil.disk_usage(root)
    summary = f"Total: {size_text(sum(size for _, size in sizes))}\nDisco livre: {size_text(usage.free)} de {size_text(usage.total)}"
    return summary, [(label, size_text(size)) for label, size in sizes]


def cleanup_storage():
    root = data_root()
    candidates = list((root / "cache").glob("**/*")) + list((root / "temp").glob("**/*"))
    cutoff = datetime.now() - timedelta(days=30)
    candidates.extend(p for p in (root / "logs").glob("**/*")
                      if p.is_file() and datetime.fromtimestamp(p.stat().st_mtime) < cutoff)
    backups = sorted((root / "backups").glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    candidates.extend(backups[5:])
    removed = freed = failed = 0
    for path in candidates:
        try:
            if path.is_file() and root.resolve() in path.resolve().parents and path.resolve() != database_path().resolve():
                freed += path.stat().st_size
                path.unlink()
                removed += 1
        except OSError:
            failed += 1
    con = connect()
    try:
        con.execute("INSERT INTO cleanup_history(executed_at,cleanup_type,removed_file_count,reclaimed_bytes,failed_file_count) VALUES(?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), "Limpeza rápida", removed, freed, failed))
        con.commit()
    finally:
        con.close()
    return f"{size_text(freed)} liberados · {removed} arquivos · {failed} falhas"


def optimize_storage():
    con = connect()
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            return False
        backup = data_root() / "backups" / f"pre_otimizacao_{datetime.now():%Y%m%d_%H%M%S}.db"
        destination = sqlite3.connect(backup)
        try:
            con.backup(destination)
        finally:
            destination.close()
        for statement in ("PRAGMA wal_checkpoint(TRUNCATE)", "PRAGMA optimize", "ANALYZE"):
            con.execute(statement)
        con.commit()
        con.execute("VACUUM")
        return True
    finally:
        con.close()


class StorageDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent); self.setWindowTitle("Armazenamento e limpeza"); self.resize(650,500); self.layout=QVBoxLayout(self); self.summary=QLabel(); self.summary.setStyleSheet("font-size:18pt;font-weight:700"); self.grid=QGridLayout(); self.layout.addWidget(self.summary); self.layout.addLayout(self.grid); buttons=QHBoxLayout(); recalc=QPushButton("Recalcular"); recalc.clicked.connect(self.refresh); clean=QPushButton("Limpeza rápida"); clean.clicked.connect(self.cleanup); optimize=QPushButton("Otimizar banco"); optimize.clicked.connect(self.optimize); buttons.addWidget(recalc); buttons.addWidget(clean); buttons.addWidget(optimize); self.layout.addLayout(buttons); self.refresh()
    def refresh(self):
        while self.grid.count():
            item=self.grid.takeAt(0)
            if item.widget():item.widget().deleteLater()
        summary, categories = storage_summary()
        for i,(name,size) in enumerate(categories):
            card=QFrame(); card.setObjectName("card"); lay=QVBoxLayout(card); lay.addWidget(QLabel(name)); value=QLabel(size); value.setStyleSheet("font-size:14pt;font-weight:700"); lay.addWidget(value); self.grid.addWidget(card,i//2,i%2)
        self.summary.setText(summary)
    def cleanup(self):
        if QMessageBox.question(self,"Limpeza","Excluir cache, temporários, logs com mais de 30 dias e backups além dos 5 mais recentes?")!=QMessageBox.Yes:return
        message = cleanup_storage()
        self.refresh()
        QMessageBox.information(self, "Limpeza", message)
    def optimize(self):
        if QMessageBox.question(self,"Otimizar","Verificar integridade, criar backup e otimizar o banco?")!=QMessageBox.Yes:return
        if not optimize_storage():
            QMessageBox.critical(self, "Banco", "Falha de integridade.")
            return
        self.refresh()
        QMessageBox.information(self, "Banco", "Banco íntegro e otimizado; nenhum registro foi excluído.")


SEARCH_PROMPT = "Informe um código de barras, parte da descrição ou do princípio ativo."


def lookup_code(text):
    code, found = search_product(text)
    if len(found["PMC"]) > 1 or len(found["PMVG"]) > 1:
        return code, None, None, "Vários registros encontrados; refine pela apresentação nas tabelas."
    pmc = found["PMC"][0] if found["PMC"] else None
    pmvg = found["PMVG"][0] if found["PMVG"] else None
    message = "" if pmc or pmvg else f"Produto não localizado para {code}."
    return code, pmc, pmvg, message


def match_barcode(pmc, pmvg):
    return next((valid for source in (pmc, pmvg) if source for i in range(1, 4)
                 if (valid := barcode(source[f"ean{i}"]))), None)


def product_details(pmc, pmvg, rate):
    row = pmc or pmvg
    first = resolved_price(pmc, "PMC", rate) if pmc else (None, "—", "")
    second = resolved_price(pmvg, "PMVG", rate) if pmvg else (None, "—", "")
    return row, first, second


def display_money(value, missing):
    return missing if value in (None, "") else "R$ " + f"{Decimal(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def record_search(code, row, pmc, pmvg):
    con = connect()
    try:
        con.execute("INSERT INTO search_history(barcode,product_name,presentation,searched_at,pmc,pmvg) VALUES(?,?,?,?,?,?)",
                    (code, row["product_name"], row["presentation"], datetime.now().isoformat(timespec="seconds"),
                     str(pmc[0]) if pmc[0] is not None else None, str(pmvg[0]) if pmvg[0] is not None else None))
        con.execute("DELETE FROM search_history WHERE id NOT IN (SELECT id FROM search_history ORDER BY id DESC LIMIT 20)")
        con.commit()
    finally:
        con.close()


def recent_searches():
    con = connect()
    try:
        rows = con.execute("SELECT barcode,product_name,presentation,searched_at,pmc,pmvg FROM search_history ORDER BY id DESC LIMIT 10").fetchall()
    finally:
        con.close()
    result = []
    for row in rows:
        try:
            time_text = datetime.fromisoformat(row["searched_at"]).strftime("%d/%m %H:%M")
        except (TypeError, ValueError):
            time_text = row["searched_at"] or "—"
        values = (time_text, row["product_name"] or "—", row["presentation"] or "—",
                  display_money(row["pmc"], "—"), display_money(row["pmvg"], "—"))
        result.append((row["barcode"], values))
    return result


def summary_text(row, pmc, pmvg):
    return (f"Produto: {row['product_name']}\nApresentação: {row['presentation']}\n"
            f"Fabricante: {row['laboratory']}\nRegistro MS: {row['ms_registration']}\n"
            f"PMC: {pmc[0] or 'não disponível'}\nPMVG: {pmvg[0] or 'não disponível'}")


class MainWindow(QMainWindow):
    SEARCH_PROMPT = SEARCH_PROMPT

    def __init__(self):
        super().__init__(); self.setWindowTitle("Consulta CMED"); self.setMinimumSize(900,620); self.resize(1050,720); self.last=None
        central=QWidget(); layout=QVBoxLayout(central); layout.setContentsMargins(24,20,24,20); top=QHBoxLayout(); title=QLabel("Consulta CMED"); title.setStyleSheet("font-size:19pt;font-weight:700"); self.location=QLabel(); settings=QPushButton("Configurações"); settings.clicked.connect(self.settings); tables=QPushButton("Gerenciar tabelas"); tables.clicked.connect(self.tables); storage=QPushButton("Armazenamento e limpeza"); storage.clicked.connect(lambda:StorageDialog(self).exec()); top.addWidget(title); top.addWidget(self.location); top.addStretch(); top.addWidget(tables); top.addWidget(storage); top.addWidget(settings); layout.addLayout(top)
        search=QHBoxLayout(); self.input=QLineEdit(); self.input.setPlaceholderText("Digite o código de barras, a descrição ou o princípio ativo"); self.input.setMinimumHeight(46); button=QPushButton("Pesquisar"); button.setObjectName("primary"); button.setMinimumHeight(46); self.input.returnPressed.connect(self.do_search); button.clicked.connect(self.do_search); search.addWidget(self.input,1); search.addWidget(button); layout.addLayout(search)
        self.message=QLabel(self.SEARCH_PROMPT); self.message.setAlignment(Qt.AlignCenter); layout.addWidget(self.message)
        self.name_matches=[]; self.name_results=QTableWidget(0,5); self.name_results.setHorizontalHeaderLabels(["Produto","Princípio ativo","Apresentação","Fabricante","Registro MS"]); self.name_results.setSelectionBehavior(QTableWidget.SelectRows); self.name_results.setSelectionMode(QTableWidget.SingleSelection); self.name_results.setEditTriggers(QTableWidget.NoEditTriggers); self.name_results.setAlternatingRowColors(True); self.name_results.verticalHeader().setVisible(False); self.name_results.horizontalHeader().setStretchLastSection(True); self.name_results.setMinimumHeight(170); self.name_results.cellActivated.connect(self.open_name_result); self.name_results.hide(); layout.addWidget(self.name_results)
        from plataforma_admin.cmed_result import CmedResult
        self.result = CmedResult(self.copy_specific_field, self.copy)
        for attr in ('name', 'presentation', 'lab', 'reg', 'pmc', 'pmvg', 'pmc_info', 'pmvg_info', 'copy_field_buttons'):
            setattr(self, attr, getattr(self.result, attr))
        self.result.hide()
        layout.addWidget(self.result)
        recent_title=QLabel("Últimas pesquisas"); recent_title.setStyleSheet("font-size:12pt;font-weight:700"); layout.addWidget(recent_title)
        self.recent=QTableWidget(0,5); self.recent.setHorizontalHeaderLabels(["Horário","Produto","Apresentação","PMC","PMVG"]); self.recent.setSelectionBehavior(QTableWidget.SelectRows); self.recent.setEditTriggers(QTableWidget.NoEditTriggers); self.recent.setAlternatingRowColors(True); self.recent.verticalHeader().setVisible(False); self.recent.horizontalHeader().setStretchLastSection(True); self.recent.setMinimumHeight(150); self.recent.setMaximumHeight(230); self.recent.cellDoubleClicked.connect(self.repeat_recent_search); layout.addWidget(self.recent)
        layout.addStretch(); disclaimer=QLabel("Os valores provêm das tabelas CMED importadas e não substituem a verificação das regras tributárias e comerciais."); disclaimer.setWordWrap(True); layout.addWidget(disclaimer); self.setCentralWidget(central); QShortcut(QKeySequence("Ctrl+L"),self,activated=self.input.setFocus); QShortcut(QKeySequence("Ctrl+,"),self,activated=self.settings); self.update_settings(); self.refresh_recent_searches(); self.restore_window_state(); self.input.setFocus()
    def restore_window_state(self):
        settings = QSettings()
        geometry = settings.value("window/geometry")
        state = settings.value("window/state")
        if geometry is not None:
            self.restoreGeometry(geometry)
        if state is not None:
            self.restoreState(state)
        if settings.value("window/maximized", False, bool):
            self.setWindowState(self.windowState() | Qt.WindowMaximized)
    def closeEvent(self, event):
        settings = QSettings()
        settings.setValue("window/geometry", self.saveGeometry())
        settings.setValue("window/state", self.saveState())
        settings.setValue("window/maximized", self.isMaximized())
        settings.sync()
        super().closeEvent(event)
    def update_settings(self): self.uf=QSettings().value("uf","SP"); self.rate=Decimal(str(QSettings().value("icms",18))); self.location.setText(f"UF {self.uf} · ICMS {self.rate}%"); apply_theme(QApplication.instance())

    def clear_search(self):
        self.input.clear()
        self.message.setText(self.SEARCH_PROMPT)
        self.name_results.hide()
        self.name_results.setRowCount(0)
        self.name_matches.clear()
        self.result.hide()
        self.last = None

    def do_search(self):
        text=self.input.text().strip(); self.result.hide(); self.name_results.hide()
        if not text:
            self.message.setText(self.SEARCH_PROMPT); return
        if not text.isdigit():
            self.search_by_name(text); return
        try: code,pmc,pmvg,message=lookup_code(text)
        except Exception as exc: self.message.setText(str(exc)); return
        if message: self.message.setText(message); return
        self.show_product(pmc,pmvg,code)
    def search_by_name(self, text):
        try: self.name_matches=search_products_by_name(text)
        except Exception as exc: self.message.setText(str(exc)); return
        if not self.name_matches:
            self.message.setText(f'Nenhum produto localizado com "{text}".'); return
        self.name_results.setRowCount(len(self.name_matches))
        for index,match in enumerate(self.name_matches):
            row=match["PMC"] or match["PMVG"]
            values=(row["product_name"] or "—",row["substance"] or "—",
                    row["presentation"] or "—",row["laboratory"] or "—",
                    row["ms_registration"] or "—")
            for column,value in enumerate(values): self.name_results.setItem(index,column,QTableWidgetItem(value))
            self.name_results.item(index,0).setData(Qt.UserRole,index)
        self.name_results.resizeColumnsToContents(); self.name_results.horizontalHeader().setStretchLastSection(True); self.name_results.show(); self.name_results.setCurrentCell(0,0); self.name_results.setFocus()
        suffix=" (primeiros 50)" if len(self.name_matches)==50 else ""
        self.message.setText(f"{len(self.name_matches)} produto(s) encontrado(s){suffix}. Selecione e pressione Enter.")
    def open_name_result(self, row, column):
        if not 0<=row<len(self.name_matches): return
        match=self.name_matches[row]; pmc=match["PMC"]; pmvg=match["PMVG"]
        code=match_barcode(pmc,pmvg)
        self.name_results.hide(); self.show_product(pmc,pmvg,code)
    def show_product(self, pmc, pmvg, code=None):
        row,p1,p2=product_details(pmc,pmvg,self.rate)
        self.name.setText(row["product_name"] or "Produto"); self.presentation.setText(row["presentation"] or "—"); self.lab.setText(row["laboratory"] or "—"); self.reg.setText(row["ms_registration"] or "—")
        self.pmc.setText(display_money(p1[0],"Não disponível")); self.pmvg.setText(display_money(p2[0],"Não disponível")); self.pmc_info.setText(f"{self.uf} · {p1[1]}"); self.pmvg_info.setText(f"{self.uf} · {p2[1]}"); self.message.setText("Correspondência completa" if pmc and pmvg else "Produto encontrado em apenas uma tabela"); self.result.show(); self.last=(row,p1,p2)
        if code: self.record_recent_search(code,row,p1,p2); self.refresh_recent_searches()
        self.input.selectAll(); self.input.setFocus()
    def record_recent_search(self, code, row, pmc, pmvg):
        record_search(code, row, pmc, pmvg)
    def refresh_recent_searches(self):
        rows = recent_searches()
        self.recent.setRowCount(len(rows))
        for index,(code,values) in enumerate(rows):
            for column,value in enumerate(values): self.recent.setItem(index,column,QTableWidgetItem(value))
            self.recent.item(index,0).setData(Qt.UserRole,code)
        self.recent.resizeColumnsToContents(); self.recent.horizontalHeader().setStretchLastSection(True)
    def repeat_recent_search(self, row, column):
        item=self.recent.item(row,0)
        if item and item.data(Qt.UserRole):
            self.input.setText(item.data(Qt.UserRole)); self.do_search()
    def copy(self):
        if not self.last:return
        QApplication.clipboard().setText(summary_text(*self.last))
        self.message.setText("Resumo copiado.")
    def copy_specific_field(self, field, value):
        QApplication.clipboard().setText(value)
        self.message.setText(f"{field} copiado.")
    def settings(self):
        if SettingsDialog(self).exec(): self.update_settings()
    def tables(self):
        dialog=TablesDialog(self); dialog.exec()


def apply_theme(app):
    s=QSettings(); theme=s.value("tema","Claro"); accent=s.value("cor","#2563eb")
    palettes={"Claro":("#f3f4f6","#ffffff","#111827","#dbe2ea"),"Escuro":("#20242b","#292e37","#f3f4f6","#424a58"),"Extraescuro":("#0c0f14","#141820","#f3f4f6","#2c3440")}; bg,surface,text,border=palettes.get(theme,palettes["Claro"])
    app.setStyleSheet(f"QWidget{{background:{bg};color:{text};font:10pt 'Segoe UI'}} QFrame#card,QGroupBox{{background:{surface};border:1px solid {border};border-radius:10px;padding:8px}} QLineEdit,QComboBox,QDoubleSpinBox,QTableWidget{{background:{surface};border:1px solid {border};border-radius:7px;padding:7px}} QPushButton{{background:{surface};border:1px solid {border};border-radius:7px;padding:8px 12px}} QPushButton#primary{{background:{accent};color:white;border:none;font-weight:700}} QLabel#price{{color:{accent};font-size:21pt;font-weight:700}}")


def import_base_cli() -> int:
    if len(sys.argv)<4: print("Uso: --import-base PMC.xlsx PMVG.xlsx"); return 2
    BASE_DB.parent.mkdir(parents=True,exist_ok=True)
    if BASE_DB.exists(): BASE_DB.unlink()
    initialize_database(BASE_DB)
    for kind,arg in (("PMC",sys.argv[2]),("PMVG",sys.argv[3])):
        count=import_sheet(Path(arg),kind,BASE_DB,lambda p,s:print(kind,p,s,flush=True)); print(kind,count)
    con=sqlite3.connect(BASE_DB); print("INTEGRITY",con.execute("PRAGMA integrity_check").fetchone()[0]); print("COUNTS",con.execute("SELECT COUNT(*) FROM pmc_products").fetchone()[0],con.execute("SELECT COUNT(*) FROM pmvg_products").fetchone()[0]); con.close(); return 0


def main() -> int:
    if "--import-base" in sys.argv: return import_base_cli()
    QCoreApplication.setOrganizationName("ConsultaCMED"); QCoreApplication.setApplicationName("ConsultaCMED")
    app=QApplication(sys.argv); app.setApplicationDisplayName("Consulta CMED")
    if ICON.exists(): app.setWindowIcon(QIcon(str(ICON)))
    if sys.platform=="win32":
        try:
            import ctypes; ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ConsultaCMED.Python")
        except (AttributeError,OSError): pass
    database_path()
    if not QSettings().value("configurado",False,bool):
        if SettingsDialog().exec()!=QDialog.Accepted:return 0
    apply_theme(app); window=MainWindow(); window.show(); return app.exec()


if __name__ == '__main__':
    raise SystemExit('Inicie a plataforma pelo Iniciar.cmd da pasta raiz.')
