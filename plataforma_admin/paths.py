from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODULE_IDS = ('cmed', 'convenios', 'devolucoes', 'tarefas', 'faturas', 'uso_interno', 'pbms', 'precificador')


class Paths:
    def __init__(self, data_root=None):
        self.project = PROJECT_ROOT
        self.root = Path(data_root).resolve() if data_root else PROJECT_ROOT
        if not self.root.is_relative_to(PROJECT_ROOT):
            raise ValueError('A versao inicial exige dados isolados dentro do projeto.')
        self.data = self.root / 'dados'
        self.config = self.root / 'configuracoes'
        self.documents = self.root / 'documentos'
        self.backups = self.root / 'backups'
        self.logs = self.root / 'logs'
        for folder in (self.data, self.config, self.documents, self.backups, self.logs):
            folder.mkdir(parents=True, exist_ok=True)

    def db(self, module):
        if module not in MODULE_IDS:
            raise KeyError(module)
        path = self.data / module / 'principal.db'
        if not path.is_file():
            raise FileNotFoundError(f'Copia inicial ausente para {module}. Consulte o README.')
        return path

    def module_dir(self, module):
        return self.db(module).parent
