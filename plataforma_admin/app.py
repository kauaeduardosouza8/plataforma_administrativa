import argparse
import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import tempfile

from PySide6.QtCore import QLockFile, QLocale, Qt

from .paths import Paths
from .safety import install_guard
from .theme import PlatformApplication, configure_fonts


def run(argv=None):
    parser = argparse.ArgumentParser(description='Plataforma administrativa pessoal')
    parser.add_argument('--data-root', help='Diretorio isolado dentro do projeto, para ensaios')
    parser.add_argument('--hub-qml', action='store_true', help='Usa a apresentação Qt Quick do HUB')
    parser.add_argument('--interface-qml', action='store_true', help='Usa a interface Qt Quick')
    parser.add_argument('--validacao-qml', action='store_true', help='Abre a cópia isolada da interface Qt Quick')
    args = parser.parse_args(argv)
    if args.validacao_qml:
        if args.data_root:
            parser.error('--validacao-qml usa uma área própria')
        from .qml_validation import prepare_validation
        paths = prepare_validation()
        args.interface_qml = True
    else:
        paths = Paths(args.data_root)
    install_guard(paths.project, work_root=paths.root if args.validacao_qml else None)
    handler = RotatingFileHandler(paths.logs / 'plataforma.log', maxBytes=2_000_000, backupCount=4, encoding='utf-8')
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    use_qml = args.hub_qml or args.interface_qml
    if use_qml:
        os.environ['QML_DISK_CACHE_PATH'] = str(paths.root / 'temporarios' / 'qml')
        PlatformApplication.setAttribute(Qt.ApplicationAttribute.AA_DisableShaderDiskCache)
    PlatformApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = PlatformApplication(sys.argv[:1])
    configure_fonts(app)
    app.setOrganizationName('PlataformaAdmin')
    app.setApplicationName('PlataformaAdministrativa')
    app.setStyle('Fusion')
    QLocale.setDefault(QLocale('pt_BR'))
    os.environ['TMP'] = str(paths.root / 'temporarios')
    os.environ['TEMP'] = os.environ['TMP']
    (paths.root / 'temporarios').mkdir(exist_ok=True)
    tempfile.tempdir = os.environ['TMP']
    lock = QLockFile(str(paths.data / 'plataforma.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(None, 'Plataforma aberta', 'Esta área de dados já está aberta em outra instância.')
        return 1
    window = None
    try:
        from .shell import Shell
        if use_qml:
            from .quick_hub import QuickModuleHub
            try:
                window = Shell(paths, hub_factory=QuickModuleHub, quick_workspace=args.interface_qml)
            except RuntimeError:
                from PySide6.QtWidgets import QMessageBox
                logging.exception('Falha ao iniciar o HUB em QML')
                QMessageBox.critical(None, 'Falha ao abrir o HUB QML', 'Consulte o log da Plataforma.')
                return 1
        else:
            window = Shell(paths)
        window.show()
        return app.exec()
    finally:
        if window is not None and not window._shutting_down:
            window.shutdown()
        lock.unlock()
