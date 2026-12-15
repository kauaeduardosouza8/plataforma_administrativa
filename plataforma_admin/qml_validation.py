"""Prepara uma área de validação independente dentro do piloto QML."""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from .paths import MODULE_IDS, PROJECT_ROOT, Paths
from .storage import inspect_database


VALIDATION_ROOT = PROJECT_ROOT / 'piloto_qml' / 'execucao' / 'qml'
AUXILIARY_RELATIVE = Path('dados/auxiliar_cobrancas/crediario.db')


def snapshot(source, destination):
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=5)) as original:
        original.execute('PRAGMA query_only=ON')
        with closing(sqlite3.connect(destination)) as copy:
            original.backup(copy)


def prepare_validation():
    if VALIDATION_ROOT.is_dir():
        return Paths(VALIDATION_ROOT)
    VALIDATION_ROOT.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=VALIDATION_ROOT.parent, prefix='q') as directory:
        staging = Paths(Path(directory) / 'v')
        for key in MODULE_IDS:
            source = PROJECT_ROOT / 'dados' / key
            destination = staging.data / key
            destination.mkdir()
            snapshot(source / 'principal.db', destination / 'principal.db')
            inspect_database(destination / 'principal.db')
            for file in source.glob('*.json'):
                shutil.copy2(file, destination / file.name)
        for file in (PROJECT_ROOT / 'configuracoes').glob('*.ini'):
            shutil.copy2(file, staging.config / file.name)
        if (PROJECT_ROOT / 'documentos').is_dir():
            shutil.copytree(PROJECT_ROOT / 'documentos', staging.documents, dirs_exist_ok=True)
        import os
        aux_env = os.environ.get('AUXILIAR_COBRANCAS_DB', '').strip()
        auxiliary = Path(aux_env) if aux_env else None
        if auxiliary and auxiliary.is_file():
            target = staging.root / AUXILIARY_RELATIVE
            target.parent.mkdir()
            snapshot(auxiliary, target)
        try:
            staging.root.rename(VALIDATION_ROOT)
        except FileExistsError:
            if not VALIDATION_ROOT.is_dir():
                raise
    return Paths(VALIDATION_ROOT)


def local_document(paths, resolved, mapped):
    """Resolve documentos históricos dentro da cópia usada para validação."""
    if mapped:
        return paths.root / mapped
    origin = PROJECT_ROOT / 'documentos'
    if resolved.is_relative_to(origin):
        return paths.documents / resolved.relative_to(origin)
    return resolved
