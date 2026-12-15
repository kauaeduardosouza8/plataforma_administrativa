"""Ferramentas da CMED com formulários Qt Quick e serviços compartilhados."""

from pathlib import Path

from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QVBoxLayout

from .quick_hub import QuickSurface


TOOLS = {'settings': 'Configurações', 'tables': 'Gerenciar tabelas', 'storage': 'Armazenamento e limpeza'}


class CmedToolModel(QObject):
    changed = Signal()
    notify = Signal(str, str)

    def __init__(self, dialog, service, theme, key):
        super().__init__(dialog)
        self.dialog, self.service, self.colors, self.key = dialog, service, theme, key
        self.settings = service.QSettings()
        self.values = {}
        self.progress_value = 0
        self.status = ''
        self.worker = None
        self.reload()

    @Property(str, constant=True)
    def kind(self):
        return self.key

    @Property('QVariantMap', constant=True)
    def theme(self):
        return self.colors

    @Property(QUrl, constant=True)
    def importFolder(self):
        return QUrl.fromLocalFile(str(self.service.ROOT))

    @Property('QVariantMap', notify=changed)
    def data(self):
        return self.values

    @Property(bool, notify=changed)
    def busy(self):
        return self.worker is not None

    @Property(int, notify=changed)
    def progress(self):
        return self.progress_value

    @Property(str, notify=changed)
    def message(self):
        return self.status

    @Slot()
    def reload(self):
        if self.key == 'settings':
            uf = self.settings.value('uf', 'SP')
            self.values = dict(states=self.service.STATES, state=uf if uf in self.service.STATES else 'SP',
                               rate=round(10 * float(self.settings.value('icms', 18))))
        elif self.key == 'tables':
            self.values = self.service.import_summaries()
        else:
            summary, categories = self.service.storage_summary()
            self.values = dict(summary=summary, categories=[dict(name=name, size=size) for name, size in categories])
        self.changed.emit()

    @Slot(str, int)
    def save(self, state, rate):
        if self.key == 'settings' and state in self.service.STATES and 0 <= rate <= 300:
            self.service.save_tax_settings(state, rate / 10)
            self.dialog.accept()

    @Slot(str, QUrl)
    def importTable(self, kind, filename):
        if self.key != 'tables' or self.busy or kind not in ('PMC', 'PMVG') or not filename.isLocalFile():
            return
        self.progress_value = 0
        self.status = f'Preparando importação {kind}…'
        self.worker = self.service.ImportThread(Path(filename.toLocalFile()), kind)
        self.worker.setParent(self.dialog)
        self.worker.update.connect(self.set_progress)
        self.worker.done.connect(self.finish_import)
        self.worker.failed.connect(self.fail_import)
        self.worker.finished.connect(self.release_worker)
        self.changed.emit()
        self.worker.start()

    @Slot(int, str)
    def set_progress(self, value, message):
        self.progress_value, self.status = value, message
        self.changed.emit()

    @Slot(str, int)
    def finish_import(self, kind, count):
        self.reload()
        self.notify.emit('Concluído', f'{kind}: {count} registros importados.')

    @Slot(str)
    def fail_import(self, error):
        self.status = 'Importação não concluída. Confira o arquivo selecionado.'
        self.changed.emit()
        self.notify.emit('Importação', error)

    @Slot()
    def release_worker(self):
        self.worker.deleteLater()
        self.worker = None
        self.changed.emit()

    @Slot(str)
    def maintain(self, action):
        if self.key != 'storage' or action not in ('cleanup', 'optimize'):
            return
        try:
            if action == 'cleanup':
                title, message = 'Limpeza', self.service.cleanup_storage()
            else:
                title = 'Banco'
                message = ('Banco íntegro e otimizado; nenhum registro foi excluído.'
                           if self.service.optimize_storage() else 'Falha de integridade.')
            self.reload()
        except Exception as error:
            title, message = 'Armazenamento e limpeza', str(error)
        self.notify.emit(title, message)

    @Slot()
    def close(self):
        self.dialog.reject()


class QuickCmedTool(QDialog):
    def __init__(self, window, service, theme, key):
        super().__init__(window)
        self.setWindowTitle(TOOLS[key])
        self.surface = QuickSurface()
        self.model = CmedToolModel(self, service, theme, key)
        self.surface.setClearColor(QColor(theme['bg']))
        self.surface.load_scene('CmedTools.qml', tool=self.model)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.surface)
        self.resize(*{'settings': (460, 150), 'tables': (600, 300), 'storage': (650, 440)}[key])

    def reject(self):
        if self.model.busy:
            self.model.status = 'Aguarde a conclusão da importação para fechar.'
            self.model.changed.emit()
            return
        super().reject()

    def closeEvent(self, event):
        if self.model.busy:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
