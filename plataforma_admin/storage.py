from contextlib import closing
from datetime import datetime
import json
import hashlib
from pathlib import Path
import shutil
import sqlite3

from .paths import MODULE_IDS


def inspect_database(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        conn.execute('PRAGMA query_only=ON')
        integrity = [r[0] for r in conn.execute('PRAGMA integrity_check')]
        fks = list(conn.execute('PRAGMA foreign_key_check'))
        if integrity != ['ok'] or fks:
            raise RuntimeError(f'Falha de integridade: {Path(path).name}')
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {'integrity': 'ok', 'foreign_key_errors': 0, 'counts': {
            t: conn.execute('SELECT COUNT(*) FROM "' + t.replace('"', '""') + '"').fetchone()[0] for t in tables}}


def create_backup(paths, reason='manual'):
    # Chamado na thread principal, sem eventos intermediarios: todas as gravacoes
    # dos modulos ficam pausadas. Importacao em curso deve bloquear esta acao.
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    folder = paths.backups / (stamp + '_' + reason)
    folder.mkdir(parents=True)
    report = {'created_at': datetime.now().astimezone().isoformat(), 'databases': {}, 'files': {},
              'scope': 'Bancos SQLite e JSONs de regras/parametros do Precificador. Documentos e demais preferencias nao fazem parte deste conjunto.'}
    for key in MODULE_IDS:
        with closing(sqlite3.connect(paths.db(key).as_uri() + '?mode=ro', uri=True)) as source:
            source.execute('PRAGMA query_only=ON')
            with closing(sqlite3.connect(folder / (key + '.db'))) as destination:
                source.backup(destination)
        report['databases'][key] = inspect_database(folder / (key + '.db'))
    for name in ('configuracoes.json', 'perfis_fiscais.json', 'regras_ncm.json',
                 'grupos_ncm.json', 'resolucoes_fiscais.json'):
        source = paths.module_dir('precificador') / name
        before = source.read_bytes()
        json.loads(before)
        destination = folder / 'precificador' / name
        destination.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, destination)
        if destination.read_bytes() != before or source.read_bytes() != before:
            raise RuntimeError('Regras alteradas durante o backup: ' + name)
        report['files'][str(destination.relative_to(folder))] = hashlib.sha256(before).hexdigest()
    (folder / 'manifesto.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return folder
