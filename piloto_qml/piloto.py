"""Entrada independente do piloto QML."""

import json
import logging
import os
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QSettings, QThread, QUrl, Qt, Property, Signal, Slot
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle


PASTA = Path(__file__).resolve().parent
EXECUCAO = PASTA / "execucao"

MODULOS = (
    ("cmed", "Consulta CMED", "Medicamentos e tabelas de preços", "medicamentos"),
    ("convenios", "Convênios", "Vendas parceladas, competências e conferência", "vendas"),
    ("devolucoes", "Devoluções", "Coletas e recebimentos de crédito", "devoluções"),
    ("tarefas", "Tarefas", "Agenda e atividades do dia", "tarefas"),
    ("faturas", "Faturas", "Convênios e emissão de documentos", "emissões"),
    ("uso_interno", "Uso interno", "Consumo e listas de produtos", "produtos"),
    ("pbms", "PBMS", "Vendas aguardando reposição", "itens"),
    ("precificador", "Precificador", "Custos, preços e controle diário de NF-e", "documentos"),
)


def preparar_execucao():
    temporarios = EXECUCAO / "temporarios"
    temporarios.mkdir(parents=True, exist_ok=True)
    for nome in ("TMP", "TEMP", "TMPDIR"):
        os.environ[nome] = str(temporarios)
    os.environ["QML_DISK_CACHE_PATH"] = str(EXECUCAO / "cache-qml")
    QGuiApplication.setAttribute(Qt.ApplicationAttribute.AA_DisableShaderDiskCache)


class LeituraAmostra(QThread):
    concluida = Signal(dict)
    falhou = Signal()

    def __init__(self, arquivo, parent):
        super().__init__(parent)
        self.arquivo = arquivo

    def run(self):
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
            for chave, *_ in MODULOS:
                registros = dados[chave]
                if not isinstance(registros, list):
                    raise ValueError(f"Lista inválida em {chave}")
                for registro in registros:
                    if not all(isinstance(registro[campo], str) for campo in ("titulo", "detalhe", "situacao")):
                        raise ValueError(f"Registro inválido em {chave}")
                    if "fila" in registro and not isinstance(registro["fila"], bool):
                        raise ValueError(f"Indicador de fila inválido em {chave}")
            self.concluida.emit(dados)
        except (OSError, ValueError, TypeError, KeyError):
            logging.exception("Falha ao ler a amostra do piloto")
            self.falhou.emit()


class Hub(QObject):
    dadosAlterados = Signal()
    estadoAlterado = Signal()
    preferenciasAlteradas = Signal()

    def __init__(self, pasta_execucao=EXECUCAO, amostra=PASTA / "demonstracao.json"):
        super().__init__()
        self.config = QSettings(str(pasta_execucao / "preferencias.ini"), QSettings.Format.IniFormat)
        self.config.setFallbacksEnabled(False)
        self._escuro = self.config.value("escuro", False, type=bool)
        self._lateral_recolhida = self.config.value("lateral_recolhida", False, type=bool)
        self._dados = {}
        self._estado = "inicial"
        self.leitura = LeituraAmostra(amostra, self)
        self.leitura.concluida.connect(self.receber_dados)
        self.leitura.falhou.connect(self.registrar_falha)

    @Property("QVariantList", constant=True)
    def modulos(self):
        return [
            {"chave": chave, "nome": nome, "descricao": descricao, "unidade": unidade}
            for chave, nome, descricao, unidade in MODULOS
        ]

    @Property("QVariantMap", notify=dadosAlterados)
    def dados(self):
        return self._dados

    @Property(str, notify=estadoAlterado)
    def estado(self):
        return self._estado

    @Property(bool, notify=preferenciasAlteradas)
    def escuro(self):
        return self._escuro

    @Property(bool, notify=preferenciasAlteradas)
    def lateralRecolhida(self):
        return self._lateral_recolhida

    @Slot()
    def alternarTema(self):
        self._escuro = not self._escuro
        self.config.setValue("escuro", self._escuro)
        self.preferenciasAlteradas.emit()

    @Slot()
    def alternarLateral(self):
        self._lateral_recolhida = not self._lateral_recolhida
        self.config.setValue("lateral_recolhida", self._lateral_recolhida)
        self.preferenciasAlteradas.emit()

    @Slot()
    def atualizar(self):
        if self.leitura.isRunning():
            return
        self._estado = "carregando"
        self.estadoAlterado.emit()
        self.leitura.start()

    @Slot(dict)
    def receber_dados(self, dados):
        self._dados = dados
        self.dadosAlterados.emit()
        self._estado = "pronto"
        self.estadoAlterado.emit()

    @Slot()
    def registrar_falha(self):
        self._estado = "erro"
        self.estadoAlterado.emit()

    @Slot()
    def encerrar(self):
        self.leitura.wait()
        self.config.sync()


def criar_motor(hub):
    motor = QQmlApplicationEngine()
    motor.setInitialProperties({"hub": hub})
    motor.load(QUrl.fromLocalFile(str(PASTA / "qml" / "Main.qml")))
    return motor


def main():
    preparar_execucao()
    logging.basicConfig(filename=EXECUCAO / "piloto.log", encoding="utf-8", level=logging.WARNING)
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Plataforma Administrativa · Piloto QML")
    app.setFont(QFont("Segoe UI", 10))
    QQuickStyle.setStyle("Basic")
    hub = Hub()
    motor = criar_motor(hub)
    if not motor.rootObjects():
        logging.error("Não foi possível abrir a interface QML do piloto")
        return 1
    app.aboutToQuit.connect(hub.encerrar)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
