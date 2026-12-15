"""Inicializa bancos SQLite e arquivos JSON locais com esquemas válidos e dados sintéticos."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plataforma_admin.paths import MODULE_IDS
from plataforma_admin.storage import inspect_database


def init_cmed(folder: Path, seed: bool) -> Path:
    from plataforma_admin.legado.cmed import main as cmed
    db = folder / 'principal.db'
    cmed.initialize_database(db)
    if seed:
        prices_pmc = json.dumps({
            'PMC_SEM_IMPOSTOS': '20.40', 'PMC_17': '24.58', 'PMC_18': '24.88', 'PMC_20': '25.50',
        })
        prices_pmvg = json.dumps({
            'PMVG_SEM_IMPOSTOS': '15.90', 'PMVG_17': '19.16', 'PMVG_18': '19.39', 'PMVG_20': '19.88',
        })
        samples = [
            ('7890000000015', 'ANALGESICO DEMONSTRATIVO', 'DIPIRONA SODICA', '500 MG COM CT BL X 20', 'LABORATORIO EXEMPLO S.A.', '1000000010011', '500100100100110'),
            ('7890000000022', 'ANTI-INFLAMATORIO DEMO', 'IBUPROFENO', '400 MG CAPS MOLE CT X 10', 'FARMACEUTICA MODELO LTDA', '1000000020022', '500100200200220'),
            ('7890000000039', 'PARACETAMOL DEMONSTRATIVO', 'PARACETAMOL', '750 MG COM REV CT BL X 20', 'LABORATORIO EXEMPLO S.A.', '1000000030033', '500100300300330'),
        ]
        with closing(sqlite3.connect(db)) as conn, conn:
            for idx, (ean, name, subst, pres, lab, reg, ggrem) in enumerate(samples, 1):
                for table, pjson, stype in (('pmc_products', prices_pmc, 'PMC'), ('pmvg_products', prices_pmvg, 'PMVG')):
                    conn.execute(
                        f"""INSERT INTO {table} (id, substance, laboratory, ggrem_code, ms_registration,
                            ean1, product_name, presentation, therapeutic_class, product_type,
                            price_regime, prices_json, stripe, source_file, imported_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'CLASSE DEMO', 'SIMILAR', 'REGULADO', ?, 'TARJA VERMELHA', 'demo.xlsx', '2026-01-01T00:00:00')""",
                        (idx, subst, lab, ggrem, reg, ean, name, pres, pjson),
                    )
                    conn.execute(
                        'INSERT INTO product_barcodes (source_type, source_record_id, barcode, matched_field) VALUES (?, ?, ?, ?)',
                        (stype, idx, ean, 'EAN 1'),
                    )
    return db


def init_convenios(folder: Path, seed: bool) -> Path:
    from plataforma_admin.legado.convenios import database, services
    db = folder / 'principal.db'
    database.init_db(db)
    if seed:
        c1 = services.salvar_cliente(None, 'COLABORADOR DEMONSTRATIVO A', '000101', 'ENTIDADE A', 1, db_path=db)
        c2 = services.salvar_cliente(None, 'COLABORADOR DEMONSTRATIVO B', '000202', 'ENTIDADE B', 1, db_path=db)
        services.registrar_venda(c1, Decimal('150.00'), 3, date.today().strftime('%Y-%m'), 'Venda sintética atual', db_path=db)
        services.registrar_venda(c1, Decimal('80.00'), 1, '2026-10', 'Venda sintética parcela única', db_path=db)
        services.registrar_venda(c2, Decimal('120.00'), 2, '2026-10', 'Venda sintética duas parcelas', db_path=db)
    return db


def init_devolucoes(folder: Path, seed: bool) -> Path:
    from plataforma_admin.legado.devolucoes.database import Database, ReturnInput, ReturnItemInput
    db_file = folder / 'principal.db'
    db = Database(db_file)
    db.initialize()
    if seed:
        if not db.list_suppliers():
            db.create_supplier('FORNECEDOR DEMONSTRATIVO LTDA', '11.222.333/0001-81')
        if not db.list_return_reasons():
            db.create_return_reason('AVARIA DE TRANSPORTE')
        if not db.list_credit_methods():
            db.create_credit_method('BOLETO / ABATIMENTO')
        sup = db.list_suppliers()[0]
        rea = db.list_return_reasons()[0]
        db.create_return(ReturnInput(
            product_description='PRODUTO DEMONSTRATIVO CX 12',
            quantity='2 UN',
            amount_cents=8500,
            amount_original='85,00',
            reason=rea['name'],
            supplier=sup['legal_name'],
            supplier_id=sup['id'],
            reason_id=rea['id'],
            origin_invoice='1001',
            return_invoice='2001',
            registered_on=date.today().isoformat(),
            items=(ReturnItemInput('PRODUTO DEMONSTRATIVO CX 12', '2', 8500, '85,00', 'UN'),),
        ))
    return db_file


def init_tarefas(folder: Path, seed: bool) -> Path:
    from plataforma_admin.legado.tarefas.database import DatabaseManager
    db_file = folder / 'principal.db'
    manager = DatabaseManager(str(db_file))
    if seed:
        manager.add_task(
            title='Revisar painel demonstrativo da plataforma',
            description='Registro sintético criado pelo inicializador',
            task_date=date.today().isoformat(),
            start_time=None,
            end_time=None,
        )
    return db_file


def init_faturas(folder: Path, seed: bool) -> Path:
    from plataforma_admin.legado.faturas import database
    db_file = folder / 'principal.db'
    database.initialize_database(db_file)
    prefs = folder / 'preferencias.json'
    if not prefs.exists():
        prefs.write_text('{}', encoding='utf-8')
    if seed and not database.list_companies(db_path=db_file):
        database.insert_company({
            'sacado': 'CONVENIO DEMONSTRATIVO LTDA',
            'endereco': 'AVENIDA EXEMPLO, 500',
            'cidade_estado': 'CIDADE - UF',
            'cep': '01001-000',
            'telefone': '(00) 0000-0000',
            'cnpj': '11.222.333/0001-81',
            'ie': 'ISENTO',
            'codigo_erp': 'DEMO01',
            'periodo_dia_inicio': 1,
            'periodo_dia_fim': 30,
            'vencimento_dia': 10,
        }, db_file)
    return db_file


def init_uso_interno(folder: Path, seed: bool) -> Path:
    from plataforma_admin.legado.uso_interno.main import Database
    db_file = folder / 'principal.db'
    cfg = folder / 'configuracoes_uso_interno.json'
    if not cfg.exists():
        cfg.write_text('{}', encoding='utf-8')
    db = Database(str(db_file))
    try:
        if seed and not db.products():
            cat_id = db.active_categories()[0][0]
            db.create_product('7890000099995', 'PAPEL A4 DEMONSTRATIVO', cat_id)
            list_id = db.active_list()[0]
            db.add_item(list_id, '7890000099995', 'PAPEL A4 DEMONSTRATIVO', 1)
    finally:
        db.close()
    return db_file


def init_pbms(folder: Path, seed: bool) -> Path:
    from plataforma_admin.legado.pbms.app import database, models, repositories
    db_file = folder / 'principal.db'
    conn = database.init_db(db_file)
    try:
        if seed:
            prod_repo = repositories.ProductRepository(conn)
            sup_repo = repositories.SupplierRepository(conn)
            if not prod_repo.list_all(limit=1):
                prod_repo.create(models.Product(
                    code=1001, ean='7890000010013', description='MEDICAMENTO PBM EXEMPLO 10MG CX 30',
                    active_principle='PRINCIPIO ATIVO DEMO', manufacturer='LABORATORIO EXEMPLO',
                    purchase_price=18.50, sale_price=26.90, ms_registry='1000000010011',
                ))
            if not sup_repo.list_all(limit=1):
                sup_repo.create(models.Supplier(name='DISTRIBUIDORA EXEMPLO LTDA', contact='(00) 0000-0000', notes=''))
    finally:
        conn.close()
    return db_file


def init_precificador(folder: Path) -> Path:
    from plataforma_admin.legado.precificador.history_repository import PricingHistoryRepository
    from plataforma_admin.legado.precificador.repository import PricingRepository
    db_file = folder / 'principal.db'
    PricingHistoryRepository(database_path=db_file)
    repo = PricingRepository(data_dir=folder)
    repo.save_settings(repo.load_settings())
    repo.save_groups(repo.load_groups())
    repo.save_profiles(repo.load_profiles())
    repo.save_rules(repo.load_rules())
    if not repo.resolutions_path.is_file():
        repo.resolutions_path.write_text('{}\n', encoding='utf-8')
    return db_file


def initialize_all(data_root: Path | None = None, *, seed: bool = True) -> dict:
    base = (Path(data_root).resolve() if data_root else ROOT) / 'dados'
    initializers = {
        'cmed': lambda f: init_cmed(f, seed),
        'convenios': lambda f: init_convenios(f, seed),
        'devolucoes': lambda f: init_devolucoes(f, seed),
        'tarefas': lambda f: init_tarefas(f, seed),
        'faturas': lambda f: init_faturas(f, seed),
        'uso_interno': lambda f: init_uso_interno(f, seed),
        'pbms': lambda f: init_pbms(f, seed),
        'precificador': init_precificador,
    }
    summary = {}
    for key in MODULE_IDS:
        folder = base / key
        db_path = folder / 'principal.db'
        if db_path.is_file():
            summary[key] = {'status': 'preservado', **inspect_database(db_path)}
            continue
        folder.mkdir(parents=True, exist_ok=True)
        created = initializers[key](folder)
        summary[key] = {'status': 'criado', **inspect_database(created)}
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description='Inicializa bancos locais demonstrativos sem sobrescrever dados existentes.')
    parser.add_argument('--data-root', help='Diretório base opcional dentro do projeto')
    parser.add_argument('--vazio', action='store_true', help='Cria apenas os esquemas vazios, sem registros demonstrativos')
    args = parser.parse_args()
    result = initialize_all(Path(args.data_root) if args.data_root else None, seed=not args.vazio)
    for key, info in result.items():
        print(f"{key:14s} -> {info['status']} (integridade={info['integrity']}, tabelas={len(info['counts'])})")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
