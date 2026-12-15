"""Barreira de SQLite e de escrita Python, alem dos caminhos explicitos dos adaptadores.

Nao e um sandbox para codigo hostil. Qt/nativo exige tambem a configuracao de
caminhos do adaptador. A leitura da origem de cobrancas usa uma entrada dedicada.
"""
from contextvars import ContextVar
import os
from pathlib import Path
import sys
import sqlite3
from urllib.parse import unquote, urlsplit

_installed = False
_root = None
_auxiliary_read_uri = ContextVar('auxiliary_read_uri', default=None)


def connect_auxiliary_readonly(path):
    """Abre somente a URI de leitura usada pelo sincronizador de cobranças."""
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    token = _auxiliary_read_uri.set(uri)
    try:
        return sqlite3.connect(uri, uri=True, timeout=3)
    finally:
        _auxiliary_read_uri.reset(token)


def database_file(value):
    text = os.fsdecode(value)
    if text == ':memory:':
        return None
    if text.startswith('file:'):
        parsed = urlsplit(text)
        if parsed.path == ':memory:':
            return None
        text = unquote(parsed.path)
        if os.name == 'nt' and len(text) > 2 and text[0] == '/' and text[2] == ':':
            text = text[1:]
    if not text:
        raise PermissionError('Banco temporario sem caminho explicito bloqueado.')
    return Path(text).resolve()


def install_guard(project_root, *, work_root=None):
    global _installed, _root
    root = Path(project_root).resolve()
    writable_root = Path(work_root).resolve() if work_root else root
    if _installed:
        if _root != root:
            raise RuntimeError('A barreira de dados nao pode mudar de raiz.')
        return
    _root = root

    def allowed_write(value):
        if isinstance(value, int):
            return
        path = Path(os.fsdecode(value)).resolve()
        if not path.is_relative_to(writable_root) or path.is_relative_to(root / 'preservado'):
            raise PermissionError(f'Escrita fora da area de trabalho bloqueada: {path}')

    def audit(event, args):
        if event == 'sqlite3.connect':
            path = database_file(args[0])
            if path is not None and (
                path.is_relative_to(root / 'preservado')
                or (not path.is_relative_to(writable_root)
                    and (work_root is not None or args[0] != _auxiliary_read_uri.get()))
            ):
                raise PermissionError(f'Banco fora da area isolada bloqueado: {path}')
        elif event == 'open':
            path, mode, flags = args
            writable = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
            if writable:
                allowed_write(path)
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir'):
            allowed_write(args[0])
        elif event in ('os.rename', 'os.replace'):
            allowed_write(args[0])
            allowed_write(args[1])
    sys.addaudithook(audit)
    original_connect = sqlite3.connect

    def authorize(action, arg1, arg2, database, trigger):
        if action == sqlite3.SQLITE_ATTACH:
            if arg1 == '':
                # VACUUM usa uma base temporaria interna sem caminho.
                return sqlite3.SQLITE_OK
            try:
                path = database_file(arg1)
                if path is not None and (not path.is_relative_to(writable_root) or path.is_relative_to(root / 'preservado')):
                    return sqlite3.SQLITE_DENY
            except (ValueError, OSError):
                return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    def guarded_connect(*args, **kwargs):
        if len(args) > 5:
            raise PermissionError('Use argumentos nomeados na conexao SQLite.')
        if 'factory' in kwargs and kwargs['factory'] is not sqlite3.Connection:
            raise PermissionError('Fabrica SQLite externa bloqueada.')
        connection = original_connect(*args, **kwargs)
        connection.set_authorizer(authorize)
        return connection

    sqlite3.connect = guarded_connect
    _installed = True
