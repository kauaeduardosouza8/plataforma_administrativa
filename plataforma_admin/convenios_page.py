"""Pagina Convenios propria, sem dependencia da janela legada ou pintura customizada."""
from contextlib import closing
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
import sqlite3

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDateEdit, QDialog,
    QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from .legado.convenios import database, services
from .table_presentation import CompactColumns

CENT = Decimal('0.01')
LAST_INSTALLMENT_ROLE = Qt.ItemDataRole.UserRole + 2


def money(value):
    return database.format_currency_br(Decimal(str(value)))


def table(headers):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    widget.setAlternatingRowColors(True)
    widget.verticalHeader().hide()
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    widget.horizontalHeader().setStretchLastSection(True)
    return widget


def populate(widget, rows, money_columns=()):
    widget.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for col, value in enumerate(values):
            cell = QTableWidgetItem(str(value))
            cell.setToolTip(str(value))
            if col in money_columns:
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            widget.setItem(row, col, cell)


def read_balance(db_path):
    """Leitura pura do historico, preservando a regra atual de recalculo do legado."""
    with closing(sqlite3.connect(db_path)) as conn:
        comps = {r[0] for r in conn.execute('SELECT DISTINCT competencia FROM fechamentos')}
        for (key,) in conn.execute("SELECT chave FROM configuracoes WHERE chave LIKE 'fechamento_unificado_%'"):
            comps.add(key.removeprefix('fechamento_unificado_'))
    result = []
    balance = Decimal('0.00')
    for comp in sorted(comps):
        entry = services.obter_fechamento_unificado(comp, db_path=db_path)
        if entry:
            diff = Decimal(str(entry['diferenca']))
            balance += diff
            result.append((comp, money(entry['valor_esperado']), money(entry['valor_recebido']), money(diff), money(balance)))
    return balance, result


def save_closing_atomic(db_path, comp, received, notes='', rate=None):
    """Preserva o formato legado e publica suas representacoes em uma transacao."""
    if not database.COMPETENCIA_REGEX.fullmatch(comp):
        raise ValueError('Competência inválida.')
    if isinstance(received,float):
        raise TypeError('Valores monetários devem usar texto ou Decimal.')
    received = database.parse_currency_br(str(received))
    if received < 0:
        raise ValueError('O valor recebido não pode ser negativo.')
    # Bloqueia outros escritores durante leitura, calculo e publicacao.
    with closing(sqlite3.connect(db_path, timeout=10)) as conn:
        conn.execute('BEGIN IMMEDIATE')
        try:
            if rate is not None:
                factor = services.normalizar_taxa_liquida(rate)
                conn.execute('INSERT INTO configuracoes(chave,valor) VALUES(?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor',
                             ('taxa_liquida', f'{factor:.4f}'))
            else:
                row_rate = conn.execute("SELECT valor FROM configuracoes WHERE chave='taxa_liquida'").fetchone()
                factor = services.normalizar_taxa_liquida(row_rate[0]) if row_rate else services.TAXA_LIQUIDA_PADRAO
            bruto = {'ENTIDADE A':Decimal('0.00'), 'ENTIDADE B':Decimal('0.00')}
            for entity,value in conn.execute('SELECT v.empresa,p.valor FROM parcelas p JOIN vendas v ON v.id=p.venda_id WHERE p.competencia=? AND v.ativo=1',(comp,)):
                bruto[entity] += Decimal(value)
            liquid = {key:(value*factor).quantize(CENT,rounding=ROUND_HALF_UP) for key,value in bruto.items()}
            gross = sum(bruto.values())
            expected = (gross*factor).quantize(CENT,rounding=ROUND_HALF_UP)
            split_total = sum(liquid.values())
            rec_a = ((received*liquid['ENTIDADE A'])/split_total).quantize(CENT,rounding=ROUND_HALF_UP) if split_total else received
            exp_a = liquid['ENTIDADE A'] if split_total else expected
            stamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            diff,status=database.reconcile_closing(received,expected)
            for entity,exp,rec in (('ENTIDADE A',exp_a,rec_a),('ENTIDADE B',expected-exp_a,received-rec_a)):
                subdiff,substatus=database.reconcile_closing(rec,exp)
                conn.execute('''INSERT INTO fechamentos(competencia,empresa,valor_esperado,valor_recebido,diferenca,situacao,data_conferencia,observacao)
                    VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(competencia,empresa) DO UPDATE SET valor_esperado=excluded.valor_esperado,
                    valor_recebido=excluded.valor_recebido,diferenca=excluded.diferenca,situacao=excluded.situacao,
                    data_conferencia=excluded.data_conferencia,observacao=excluded.observacao''',
                    (comp,entity,f'{exp:.2f}',f'{rec:.2f}',f'{subdiff:.2f}',substatus,stamp,notes))
            payload={'competencia':comp,'empresa':'UNIFICADO','valor_esperado':f'{expected:.2f}',
                'valor_recebido':f'{received:.2f}','diferenca':f'{diff:.2f}','situacao':status,
                'data_conferencia':stamp,'observacao':notes,'total_bruto_unificado':f'{gross:.2f}',
                'total_liquido_unificado':f'{expected:.2f}'}
            conn.execute('INSERT INTO configuracoes(chave,valor) VALUES(?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor',
                ('fechamento_unificado_'+comp,json.dumps(payload,ensure_ascii=False)))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return payload


class CustomerDialog(QDialog):
    def __init__(self, db_path, customer=None, parent=None):
        super().__init__(parent)
        self.db_path=db_path
        self.customer=customer or {}
        self.saved_id=None
        self.setWindowTitle('Funcionário')
        self.setMinimumWidth(440)
        form=QFormLayout(self)
        self.name=QLineEdit(self.customer.get('nome',''))
        self.card=QLineEdit(str(self.customer.get('numero_cartao','')))
        self.entity=QComboBox()
        self.entity.addItems(['ENTIDADE A','ENTIDADE B'])
        self.entity.setCurrentText(self.customer.get('empresa','ENTIDADE A'))
        self.active=QCheckBox('Ativo')
        self.active.setChecked(bool(self.customer.get('ativo',1)))
        for label,widget in (('Nome',self.name),('Cartão',self.card),('Empresa',self.entity),('',self.active)):
            form.addRow(label,widget)
        self.message=QLabel('')
        self.message.setWordWrap(True)
        form.addRow(self.message)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setAutoDefault(False)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.name.setFocus()
        self.name.returnPressed.connect(lambda:(self.card.setFocus(),self.card.selectAll()))
        self.card.returnPressed.connect(self.entity.setFocus)

    def save(self):
        try:
            if self.customer and self.customer.get('empresa')!=self.entity.currentText():
                result=QMessageBox.question(self,'Alterar empresa','As vendas anteriores permanecerão na empresa histórica. Confirmar a alteração?')
                if result!=QMessageBox.StandardButton.Yes:
                    return
            self.saved_id=services.salvar_cliente(self.customer.get('id'),self.name.text(),self.card.text(),self.entity.currentText(),int(self.active.isChecked()),db_path=self.db_path)
            self.accept()
        except Exception as exc:
            self.message.setText(str(exc))


class SaleDialog(QDialog):
    def __init__(self,db_path,parent=None):
        super().__init__(parent)
        self.db_path=db_path
        self.setWindowTitle('Nova venda')
        self.resize(620,500)
        layout=QVBoxLayout(self)
        form=QFormLayout()
        row=QHBoxLayout()
        self.customer=QComboBox()
        self.customer.setEditable(True)
        self.customer.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.customer.currentIndexChanged.connect(self.update_entity)
        row.addWidget(self.customer,1)
        add=QPushButton('Cadastrar')
        add.clicked.connect(self.add_customer)
        row.addWidget(add)
        form.addRow('Funcionário',row)
        self.entity=QLabel('')
        form.addRow('Empresa',self.entity)
        self.amount=QLineEdit()
        self.amount.setPlaceholderText('0,00')
        self.count=QSpinBox()
        self.count.setRange(1,600)
        self.first=QDateEdit(QDate.currentDate())
        self.first.setDisplayFormat('MM/yyyy')
        self.first.setCalendarPopup(True)
        self.notes=QLineEdit()
        for label,widget in (('Valor total',self.amount),('Parcelas',self.count),('Primeira competência',self.first),('Observação',self.notes)):
            form.addRow(label,widget)
        layout.addLayout(form)
        self.preview=table(['Parcela','Vencimento','Valor'])
        layout.addWidget(self.preview)
        self.message=QLabel('')
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setAutoDefault(False)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.amount.textChanged.connect(self.refresh_preview)
        self.count.valueChanged.connect(self.refresh_preview)
        self.first.dateChanged.connect(self.refresh_preview)
        self.amount.returnPressed.connect(lambda:self.count.setFocus())
        self.count.lineEdit().returnPressed.connect(lambda:self.first.setFocus())
        self.customer.lineEdit().returnPressed.connect(self.amount.setFocus)
        self.first.lineEdit().returnPressed.connect(self.notes.setFocus)
        self.notes.returnPressed.connect(self.save)
        self.reload_customers()

    def reload_customers(self,selected=None):
        self.customer.clear()
        for client in services.listar_clientes(db_path=self.db_path):
            self.customer.addItem(f"{client['nome']} · {client['numero_cartao']}",client)
            if selected==client['id']:
                self.customer.setCurrentIndex(self.customer.count()-1)
        self.update_entity()

    def update_entity(self,*args):
        if hasattr(self,'entity'):
            self.entity.setText((self.customer.currentData() or {}).get('empresa',''))

    def add_customer(self):
        dialog=CustomerDialog(self.db_path,parent=self)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.reload_customers(dialog.saved_id)

    def refresh_preview(self,*args):
        try:
            rows=services.calcular_previa_parcelas(self.amount.text(),self.count.value(),self.first.date().toString('yyyy-MM'))
            populate(self.preview,[(f"{r['numero_parcela']}/{r['total_parcelas']}",r['vencimento_br'],r['valor_formatado']) for r in rows])
            self.message.clear()
        except Exception as exc:
            self.preview.setRowCount(0)
            self.message.setText(str(exc))

    def save(self):
        try:
            client=self.customer.currentData()
            if not client or self.customer.currentText()!=f"{client['nome']} · {client['numero_cartao']}":
                raise ValueError('Selecione um funcionário cadastrado.')
            services.registrar_venda(client['id'],self.amount.text(),self.count.value(),self.first.date().toString('yyyy-MM'),self.notes.text(),db_path=self.db_path)
            self.accept()
        except Exception as exc:
            self.message.setText(str(exc))


class ClosingDialog(QDialog):
    def __init__(self,db_path,comp,parent=None):
        super().__init__(parent)
        self.db_path=db_path
        self.comp=comp
        self.setWindowTitle('Fechamento · '+comp)
        self.setMinimumWidth(440)
        form=QFormLayout(self)
        summary=services.obter_resumo_unificado_competencia(comp,db_path=db_path)
        self.gross_total=summary['total_bruto_unificado']
        self.expected=summary['total_liquido_unificado']
        form.addRow('Bruto',QLabel(money(self.gross_total)))
        self.rate=QLineEdit(summary['taxa_percentual'].removesuffix('%'))
        self.expected_label=QLabel(money(self.expected))
        form.addRow('Taxa líquida (%)',self.rate)
        form.addRow('Líquido esperado',self.expected_label)
        self.received=QLineEdit()
        self.notes=QLineEdit()
        saved=services.obter_fechamento_unificado(comp,db_path=db_path)
        if saved:
            self.received.setText(str(saved['valor_recebido']).replace('.',','))
            self.notes.setText(saved.get('observacao',''))
        self.diff=QLabel('Informe o recebido')
        self.message=QLabel('')
        self.message.setWordWrap(True)
        self.rate.textChanged.connect(self.reconcile)
        self.received.textChanged.connect(self.reconcile)
        form.addRow('Valor recebido',self.received)
        form.addRow('Diferença',self.diff)
        form.addRow('Observação',self.notes)
        form.addRow(self.message)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.reconcile()

    def reconcile(self,*args):
        try:
            factor=services.normalizar_taxa_liquida(self.rate.text())
            self.expected=(self.gross_total*factor).quantize(CENT,rounding=ROUND_HALF_UP)
            self.expected_label.setText(money(self.expected))
        except (ValueError,ArithmeticError):
            pass
        try:
            received=database.parse_currency_br(self.received.text())
            diff,status=database.reconcile_closing(received,self.expected)
            self.diff.setText(f'{money(diff)} · {status}')
        except (ValueError,ArithmeticError):
            self.diff.setText('Informe o recebido')

    def save(self):
        try:
            save_closing_atomic(self.db_path,self.comp,self.received.text(),self.notes.text(),rate=self.rate.text())
            self.accept()
        except Exception as exc:
            self.message.setText(str(exc))


class ConveniosWindow(QMainWindow):
    def __init__(self,db_path):
        super().__init__()
        self.db_path=db_path
        self.active_grid=None
        central=QWidget()
        layout=QVBoxLayout(central)
        layout.setContentsMargins(18,14,18,14)
        header=QHBoxLayout()
        title=QLabel('Convênios Corporativos')
        title.setObjectName('cardTitle')
        header.addWidget(title)
        header.addStretch()
        self.balance=QPushButton('Saldo')
        self.balance.clicked.connect(self.open_balance)
        header.addWidget(self.balance)
        new=QPushButton('Nova venda')
        new.setProperty('primary',True)
        new.clicked.connect(self.new_sale)
        header.addWidget(new)
        layout.addLayout(header)
        self.pages=QTabWidget()
        layout.addWidget(self.pages,1)
        monthly=QWidget()
        monthly_layout=QVBoxLayout(monthly)
        controls=QHBoxLayout()
        prev=QPushButton('‹')
        prev.setMaximumWidth(36)
        prev.clicked.connect(lambda:self.month.setDate(self.month.date().addMonths(-1)))
        controls.addWidget(prev)
        self.month=QDateEdit(QDate.currentDate())
        self.month.setDisplayFormat('MM/yyyy')
        self.month.setCalendarPopup(True)
        self.month.dateChanged.connect(self.refresh)
        controls.addWidget(self.month)
        nxt=QPushButton('›')
        nxt.setMaximumWidth(36)
        nxt.clicked.connect(lambda:self.month.setDate(self.month.date().addMonths(1)))
        controls.addWidget(nxt)
        self.search=QLineEdit()
        self.search.setPlaceholderText('Buscar funcionário ou cartão…')
        self.search.textChanged.connect(self.refresh)
        controls.addWidget(self.search,1)
        delete=QPushButton('Excluir venda')
        delete.clicked.connect(self.delete_sale)
        controls.addWidget(delete)
        close=QPushButton('Fechamento')
        close.clicked.connect(self.open_closing)
        controls.addWidget(close)
        monthly_layout.addLayout(controls)
        columns=QHBoxLayout()
        self.tables={}
        self.counts={}
        for entity in ('ENTIDADE A','ENTIDADE B'):
            box=QVBoxLayout()
            count=QLabel(entity)
            self.counts[entity]=count
            box.addWidget(count)
            grid=table(['✓','Funcionário','Venda','Parcela','Nº'])
            grid.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
            grid.horizontalHeader().setStretchLastSection(False)
            grid.itemChanged.connect(self.check_changed)
            self.tables[entity]=grid
            grid.itemSelectionChanged.connect(lambda entity=entity:self.select_grid(entity))
            box.addWidget(grid,1)
            columns.addLayout(box,1)
        monthly_layout.addLayout(columns,1)
        self.summary=QLabel('')
        self.summary.setWordWrap(True)
        self.monthly_footer = QHBoxLayout()
        self.monthly_footer.addWidget(self.summary, 1)
        monthly_layout.addLayout(self.monthly_footer)
        self.pages.addTab(monthly,'Competência')
        clients=QWidget()
        client_layout=QVBoxLayout(clients)
        tools=QHBoxLayout()
        self.client_search=QLineEdit()
        self.client_search.setPlaceholderText('Buscar funcionário ou cartão…')
        self.client_search.textChanged.connect(self.refresh_clients)
        tools.addWidget(self.client_search,1)
        for label,callback in (('Cadastrar',lambda:self.edit_customer(False)),('Editar',lambda:self.edit_customer(True)),('Desativar',self.deactivate_customer)):
            button=QPushButton(label)
            button.clicked.connect(callback)
            tools.addWidget(button)
        client_layout.addLayout(tools)
        self.client_table=table(['Nome','Cartão','Empresa','Acumulado','Situação'])
        self.client_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.client_table.doubleClicked.connect(lambda:self.edit_customer(True))
        client_layout.addWidget(self.client_table)
        self.pages.addTab(clients,'Funcionários')
        self.setCentralWidget(central)
        QShortcut(QKeySequence('F3'),self,activated=self.new_sale)
        QShortcut(QKeySequence('Ctrl+N'),self,activated=lambda:self.edit_customer(False))
        QShortcut(QKeySequence('F5'),self,activated=self.refresh_all)
        QShortcut(QKeySequence('Ctrl+F'),self,activated=lambda:(self.client_search if self.pages.currentIndex()==1 else self.search).setFocus())
        self.refresh_all()

    def install_compact_columns(self, settings):
        columns = [CompactColumns(grid, settings, 'table/monthly_compact', (0, 1, 3, 4), (1,))
                   for grid in self.tables.values()]
        first, second = columns
        self.monthly_footer.addWidget(first.button)
        second.button.setParent(self)
        second.button.hide()
        first.button.clicked.connect(lambda: second.set_compact(first.compact, remember=False))

    def refresh(self,*args):
        comp=self.month.date().toString('yyyy-MM')
        for entity,grid in self.tables.items():
            rows=services.listar_parcelas_competencia(comp,entity,db_path=self.db_path,busca=self.search.text())
            grid.blockSignals(True)
            populate(grid,[('',r['cliente_nome'],money(r['valor_total']),money(r['valor']),f"{r['numero_parcela']}/{r['total_parcelas']}") for r in rows], (2, 3))
            for index,row in enumerate(rows):
                item=grid.item(index,0)
                item.setFlags(Qt.ItemFlag.ItemIsUserCheckable|Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsSelectable)
                item.setData(Qt.ItemDataRole.UserRole,row['id'])
                item.setData(Qt.ItemDataRole.UserRole+1,row['venda_id'])
                item.setCheckState(Qt.CheckState.Checked if row['conferido'] else Qt.CheckState.Unchecked)
                is_last = row['numero_parcela'] == row['total_parcelas']
                for column in range(grid.columnCount()):
                    cell = grid.item(index, column)
                    cell.setData(LAST_INSTALLMENT_ROLE, is_last)
                    if is_last:
                        cell.setToolTip(f'{cell.text()}\nÚltima parcela desta compra'.strip())
            grid.blockSignals(False)
            checked=sum(bool(r['conferido']) for r in rows)
            self.counts[entity].setText(f'{entity} · {checked}/{len(rows)} conferidas')
        summary=services.obter_resumo_unificado_competencia(comp,db_path=self.db_path)
        self.summary.setText('Bruto: '+money(summary['total_bruto_unificado'])+f"     Líquido esperado · {summary['taxa_percentual']}: "+money(summary['total_liquido_unificado']))
        balance,_=read_balance(self.db_path)
        self.balance.setText('Saldo: '+money(balance))
        self.balance.setToolTip('Saldo recalculado segundo a regra atual do módulo Convênios. Abrir extrato.')
        self.apply_platform_theme(QApplication.instance().theme_colors)

    def apply_platform_theme(self, colors):
        for grid in self.tables.values():
            blocked = grid.blockSignals(True)
            try:
                for row in range(grid.rowCount()):
                    for col in range(grid.columnCount()):
                        item = grid.item(row, col)
                        last = bool(item.data(LAST_INSTALLMENT_ROLE))
                        item.setBackground(QBrush(QColor(colors['last_bg'])) if last else QBrush())
                        item.setForeground(QBrush(QColor(colors['last_text'])) if last else QBrush())
                        font = item.font()
                        font.setBold(last and col == 4)
                        item.setFont(font)
            finally:
                grid.blockSignals(blocked)

    def refresh_clients(self,*args):
        self.clients=services.listar_clientes(busca=self.client_search.text(),apenas_ativos=False,db_path=self.db_path)
        populate(self.client_table,[(c['nome'],c['numero_cartao'],c['empresa'],c.get('total_acumulado_formatado',money(c.get('total_acumulado',0))),'Ativo' if c['ativo'] else 'Inativo') for c in self.clients], (3,))

    def refresh_all(self):
        self.refresh()
        self.refresh_clients()

    def check_changed(self,item):
        if item.column()!=0:
            return
        try:
            services.atualizar_auditoria_parcela(item.data(Qt.ItemDataRole.UserRole),item.checkState()==Qt.CheckState.Checked,db_path=self.db_path)
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self,'Conferência não salva',str(exc))

    def edit_customer(self,edit=False):
        row=self.client_table.currentRow()
        if edit and row<0:
            return
        dialog=CustomerDialog(self.db_path,self.clients[row] if edit else None,self)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.refresh_all()

    def deactivate_customer(self):
        row=self.client_table.currentRow()
        if row<0:
            return
        if QMessageBox.question(self,'Desativar funcionário','Desativar o funcionário selecionado? O histórico será preservado.')==QMessageBox.StandardButton.Yes:
            services.desativar_cliente(self.clients[row]['id'],db_path=self.db_path)
            self.refresh_clients()

    def new_sale(self):
        dialog=SaleDialog(self.db_path,self)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.refresh_all()

    def delete_sale(self):
        grid=self.active_grid
        if grid is None or not grid.selectedItems():
            return
        item=grid.item(grid.currentRow(),0)
        if QMessageBox.question(self,'Excluir venda','Desativar a venda inteira e suas parcelas em todas as competências? O histórico será preservado.')==QMessageBox.StandardButton.Yes:
            services.excluir_venda(item.data(Qt.ItemDataRole.UserRole+1),db_path=self.db_path)
            self.refresh_all()

    def select_grid(self,entity):
        selected=self.tables[entity]
        if selected.selectedItems():
            self.active_grid=selected
            for key,grid in self.tables.items():
                if key!=entity:
                    grid.clearSelection()

    def open_closing(self):
        dialog=ClosingDialog(self.db_path,self.month.date().toString('yyyy-MM'),self)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.refresh()

    def open_balance(self):
        dialog=QDialog(self)
        dialog.setObjectName('conveniosLedger')
        dialog.setWindowTitle('Extrato do saldo')
        dialog.resize(760,480)
        layout=QVBoxLayout(dialog)
        balance,rows=read_balance(self.db_path)
        title = QLabel('Saldo recalculado: '+money(balance))
        title.setObjectName('ledgerTotal')
        layout.addWidget(title)
        grid=table(['Competência','Esperado','Recebido','Diferença','Saldo'])
        grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        populate(grid,rows,(1, 2, 3, 4))
        layout.addWidget(grid)
        dialog.exec()
