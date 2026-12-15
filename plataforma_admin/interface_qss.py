"""Camada visual dos temas sobre os controles Qt compartilhados."""

from .style_catalog import STYLES


def interface_stylesheet(c):
    style = c.get('interface_style')
    profile = STYLES.get(style)
    if profile is None:
        return ''
    editorial = style == 'atelie'
    panel_radius, control_radius = (12, 7) if editorial else (18, 11)
    title_family = 'Georgia' if editorial else 'Segoe UI'
    title_weight = 400 if editorial else 600
    if 'shape' in profile:
        panel_radius, control_radius, title_family, title_weight = profile['shape']
    return f'''
    QFrame#platformHeader {{ background:{c['bg']}; border:0; border-bottom:1px solid {c['border']}; }}
    QLabel#platformBrand {{ font-size:12pt; font-weight:600; color:{c['text']}; }}
    QLabel#styleBadge {{ color:{c['muted']}; padding:2px 8px; font-size:9pt; }}
    QFrame#moduleRail {{ background:{c['nav_bg']}; border:0; border-right:1px solid {c['border']}; }}
    QScrollArea#railScroll, QWidget#railViewport, QWidget#moduleNavigation {{ background:{c['nav_bg']}; border:0; }}
    QFrame#moduleHeader {{ background:{c['bg']}; border:0; border-bottom:1px solid {c['border']}; }}
    QLabel#moduleTitle, QLabel#pageTitle, QLabel#hubTitle, QLabel#cmedProduct {{
        font-family:"{title_family}"; font-weight:{title_weight}; }}
    QLabel#moduleTitle {{ font-size:16pt; }}
    QLabel#hubTitle {{ font-size:23pt; }}
    QLabel#hubWelcomeTitle {{ font-family:"{title_family}"; font-size:13pt;
        font-weight:{title_weight}; color:{c['hero_text']}; background:transparent; }}
    QFrame#hubWelcome {{ background:{c['hero_bg']}; border:0; border-radius:{panel_radius}px; }}
    QPushButton#hubShortcut {{ background:{c['surface']}; color:{c['text']};
        border:1px solid {c['border']}; padding:4px 9px; }}
    QPushButton#hubShortcut:hover, QPushButton#hubShortcut:focus {{ border-color:{c['accent_ink']}; }}
    QFrame#viewNotice {{ background:{c['surface']}; border:1px solid {c['border']};
        border-radius:{panel_radius}px; }}
    QLabel#viewNoticeTitle {{ color:{c['text']}; font-size:12pt; font-weight:600; }}
    QPushButton#moduleNav {{ color:{c['nav_text']};
        border-radius:{control_radius}px; background:transparent; border:1px solid transparent; }}
    QPushButton#moduleNav:hover {{ background:{c['nav_active']}; border-color:{c['nav_active']}; }}
    QPushButton#moduleNav:checked {{ background:{c['nav_active']}; color:{c['nav_active_text']};
        border:1px solid {c['nav_active']}; }}
    QPushButton#moduleNav:focus {{ border:1px solid {c['nav_text']}; }}
    QPushButton#moduleCard, QFrame#moduleCard, QFrame[card="true"], QFrame[summary_box="true"],
    QGroupBox, QFrame#usageMetric, QFrame#cmedResult {{
        background:{c['surface']}; border:1px solid {c['border']}; border-radius:{panel_radius}px; }}
    QPushButton#moduleCard:hover, QPushButton#moduleCard:focus {{
        background:{c['hero_bg']}; border:1px solid {c['accent_ink']}; }}
    QPushButton#moduleCard:pressed {{ background:{c['field']}; }}
    QLabel#cardTitle {{ font-size:12pt; font-weight:600; }}
    QLabel#cardArrow {{ color:{c['accent_ink']}; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit,
    QTimeEdit, QComboBox {{ border-radius:{control_radius}px; padding:5px 7px; }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus,
    QDoubleSpinBox:focus, QDateEdit:focus, QComboBox:focus {{ border-color:{c['accent_ink']}; }}
    QPushButton, QToolButton {{ border-radius:{control_radius}px; padding:6px 10px; }}
    QPushButton#personalizationButton {{ background:{c['hero_bg']}; color:{c['hero_text']}; }}
    QPushButton[primary="true"], QPushButton#primary, QPushButton#primaryButton,
    QPushButton#primaryAction {{ background:{c['accent']}; color:{c['accent_text']}; border:0; }}
    QPushButton[primary="true"]:disabled {{ background:{c['field']}; color:{c['muted']};
        border:1px solid {c['border']}; }}
    QPushButton#filterChip {{ background:{c['hero_bg']}; color:{c['hero_text']};
        border:1px solid {c['border']}; padding:3px 8px; }}
    QPushButton#filterChip:hover, QPushButton#filterChip:focus {{ border-color:{c['accent_ink']}; }}
    QFrame#contextDetails {{ background:{c['surface']}; border:1px solid {c['border']};
        border-radius:{panel_radius}px; }}
    QLabel#contextTitle {{ font-family:"{title_family}"; font-size:11pt; font-weight:{title_weight}; }}
    QLabel#contextCaption {{ color:{c['muted']}; }}
    QTableWidget, QTableView, QListWidget, QTreeWidget {{ border-radius:{control_radius}px;
        background:{c['surface']}; alternate-background-color:{c['field']}; border:1px solid {c['border']}; }}
    QTableView::item, QTreeWidget::item, QListWidget::item {{ padding:3px; }}
    QTableView::item:selected, QTreeWidget::item:selected, QListWidget::item:selected {{
        background:{c['selection']}; color:{c['selection_text']}; }}
    QHeaderView::section {{ background:{c['field']}; color:{c['muted']}; padding:6px;
        font-weight:500; border:0; border-bottom:1px solid {c['border']}; }}
    QTabWidget#workspaceTabs::pane {{ background:{c['bg']}; border:0; }}
    QTabBar::tab {{ background:{c['bg']}; color:{c['muted']}; padding:8px 14px;
        border:1px solid transparent; border-radius:{control_radius}px; margin:3px 3px 3px 0; }}
    QTabBar::tab:selected {{ background:{c['hero_bg']}; color:{c['text']};
        border:1px solid {c['border']}; }}
    QTabBar#taskViewTabs::tab {{ padding:7px 3px; margin:0; border:0;
        border-bottom:2px solid transparent; border-radius:0; background:transparent; }}
    QTabBar#taskViewTabs::tab:selected {{ border-bottom:2px solid {c['accent_ink']}; color:{c['text']}; }}
    QFrame#leftPanel {{ background:{c['deep']}; border:1px solid {c['border']}; border-radius:{panel_radius}px; }}
    QFrame#rightPanel {{ background:{c['bg']}; border:0; }}
    QFrame#dayHero {{ background:{c['bg']}; border:0; }}
    QLabel#dayHeaderLabel {{ font-family:"{title_family}"; font-weight:{title_weight}; }}
    QLabel#headerClockLabel {{ font-family:"{title_family}"; background:transparent; border:0;
        font-weight:{title_weight}; padding:2px 4px; }}
    QFrame#taskCard, QFrame#taskCardCompleted {{ background:{c['surface']};
        border:1px solid {c['border']}; border-radius:{control_radius}px; }}
    QLabel#taskTitleCompleted {{ color:{c['muted']}; text-decoration:line-through; }}
    QFrame#categoryStripeContainer, QFrame#taskCardContent, QFrame#cardInfoPage {{ background:transparent; border:0; }}
    QScrollBar:vertical {{ background:{c['bg']}; width:8px; margin:0; }}
    QScrollBar::handle:vertical {{ background:{c['border']}; min-height:24px; border-radius:4px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
    QScrollBar:horizontal {{ background:{c['bg']}; height:8px; margin:0; }}
    QScrollBar::handle:horizontal {{ background:{c['border']}; min-width:24px; border-radius:4px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width:0; }}
    QMenu {{ padding:5px; border-radius:{control_radius}px; }}
    QMenu::item {{ padding:7px 18px; border-radius:5px; }}
    QDialogButtonBox QPushButton {{ min-width:70px; }}
    QGroupBox {{ margin-top:8px; padding-top:12px; }}
    QGroupBox::title {{ subcontrol-origin:margin; subcontrol-position:top left; left:12px; padding:0 4px; }}
    QGroupBox#invoiceFieldGroup::title {{ color:{c['text']}; font-weight:600; }}
    QLabel#invoiceFieldError {{ color:{c['danger']}; font-weight:600; }}
    QFrame#invoiceSummary {{ background:{c['hero_bg']}; border:1px solid {c['border']}; border-radius:{panel_radius}px; }}
    QFrame#invoiceSummary QLabel {{ color:{c['hero_text']}; }}
    QFrame#invoiceSummary QLabel#muted {{ color:{c['hero_muted']}; }}
    QLabel#invoiceSummaryTitle {{ font-family:"{title_family}"; font-size:14pt; font-weight:{title_weight}; }}
    QLabel#invoiceAmount {{ font-family:"{title_family}"; font-size:21pt; font-weight:{title_weight}; }}
    ''' + (f'''
    QFrame#taskCard, QFrame#taskCardCompleted {{ background:transparent; border:0;
        border-bottom:1px solid {c['border']}; border-radius:0; }}
    QGroupBox::title {{ color:{c['text']}; subcontrol-origin:margin; left:12px; }}
    ''' if editorial else '') + collection_stylesheet(c, profile, title_family) + module_theme_stylesheet(c, style)


def district_neon_stylesheet(c):
    return f'''
    QFrame#platformHeader {{ border-bottom-color:{c['chrome_accent']}; }}
    QLabel#platformBrand, QLabel#styleBadge, QLabel#moduleSection, QStatusBar {{
        font-family:"Consolas"; }}
    QFrame#moduleHeader {{ background:{c['field']}; border-top:1px solid {c['border']};
        border-bottom:1px solid {c['accent_ink']}; }}
    QLabel#moduleTitle, QLabel#hubTitle {{ color:{c['accent_ink']}; }}
    QLabel#moduleSection {{ color:{c['text']}; border-left:1px solid {c['border']}; padding-left:8px; }}
    QFrame#moduleRail {{ border-right-color:{c['chrome_accent']}; }}
    QPushButton#moduleNav:checked, QPushButton#moduleNav:hover {{ border-color:{c['chrome_accent']}; }}
    QFrame#hubWelcome {{ background:{c['field']}; border-top:1px solid {c['border']};
        border-left:2px solid {c['accent_ink']}; border-bottom:1px solid {c['border']}; }}
    QPushButton#hubShortcut {{ font-family:"Consolas"; }}
    QFrame#viewNotice, QFrame#invoiceSummary, QFrame#cmedResult, QFrame#leftPanel, QFrame#contextDetails {{
        border-top:1px solid {c['accent_ink']}; }}
    QLabel#contextCaption, QPushButton#filterChip {{ font-family:"Consolas"; }}
    QLabel#contextTitle {{ color:{c['accent_ink']}; }}
    QTableView, QTreeView {{ border-color:{c['border']}; gridline-color:{c['border']}; }}
    QHeaderView {{ color:{c['accent_text']}; }}
    QHeaderView::section, QTableCornerButton::section {{
        background:{c['accent']}; color:{c['accent_text']};
        border:0; border-right:1px solid {c['border']}; border-bottom:1px solid {c['border']}; }}
    QHeaderView::section {{ font-family:"Consolas"; font-weight:600; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{ border-bottom:1px solid {c['accent_ink']}; }}
    QToolTip {{ border-color:{c['accent_ink']}; }}
    '''


def module_theme_stylesheet(c, style):
    if 'sunset' in c:
        peach, pink, violet = c['sunset']
        return f'''
        QFrame#platformHeader {{ border-bottom:3px solid qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 {peach}, stop:0.5 {pink}, stop:1 {violet}); }}
        QLabel#hubTitle, QLabel#moduleTitle {{ color:{c['accent_ink']}; }}
        QFrame#hubWelcome {{ border-left:3px solid {c['accent_ink']}; }}
        QHeaderView::section {{ border-bottom:1px solid {c['accent_ink']}; }}
        QPushButton#moduleNav:checked {{ border-color:{c['chrome_accent']}; }}
        QPushButton#moduleNav:focus {{ border-color:{c['nav_text']}; }}
        '''
    if style == 'distrito_neon':
        return district_neon_stylesheet(c)
    if style == 'codice_real':
        return f'''
        QDialog#conveniosLedger {{ background:{c['deep']}; }}
        QDialog#conveniosLedger QLabel#ledgerTotal {{ background:{c['hero_bg']}; color:{c['hero_text']};
            font-family:"Georgia"; font-size:15pt; padding:12px;
            border-top:1px solid {c['accent_ink']}; border-bottom:3px double {c['accent_ink']}; }}
        QDialog#conveniosLedger QTableWidget {{ border-color:{c['accent_ink']}; }}
        QDialog#conveniosLedger QHeaderView::section {{ font-family:"Georgia"; color:{c['text']}; }}
        '''
    if style == 'orbita':
        return f'''
        QFrame#contextDetails {{ background:{c['hero_bg']}; border-left:3px solid {c['accent_ink']}; }}
        QFrame#contextDetails QLabel {{ color:{c['hero_text']}; }}
        QFrame#contextDetails QLabel#contextCaption {{ color:{c['hero_muted']}; }}
        '''
    if style == 'oficina_74':
        return f'''
        QLabel#ListTitle {{ background:{c['field']}; color:{c['text']}; font-family:"Bahnschrift";
            border-left:4px solid {c['accent_ink']}; padding:4px 8px; }}
        '''
    if style == 'riviera_1930':
        return '''
        QFrame#invoiceSummary { background:#fff6e4; border:3px double #8b6532; }
        QFrame#invoiceSummary QLabel { color:#20382e; }
        QFrame#invoiceSummary QLabel#muted { color:#5e4e36; }
        QLabel#invoiceSummaryTitle { border-bottom:1px solid #8b6532; padding-bottom:5px; }
        '''
    return ''


def collection_stylesheet(c, profile, font):
    if 'chrome_accent' not in c:
        return ''
    layout = profile['hub']
    qss = f'''
    QFrame#platformHeader, QTabBar#workspaceTabBar {{ background:{c['nav_bg']}; }}
    QFrame#platformHeader {{ border-color:{c['nav_active']}; }}
    QFrame#platformHeader QLabel {{ color:{c['nav_text']}; }}
    QFrame#platformHeader QLabel#styleBadge {{ color:{c['chrome_accent']}; }}
    QTabBar#workspaceTabBar::tab {{ background:{c['nav_bg']}; color:{c['nav_text']}; }}
    QTabBar#workspaceTabBar::tab:hover, QTabBar#workspaceTabBar::tab:selected {{
        background:{c['nav_active']}; color:{c['nav_active_text']}; border:1px solid {c['chrome_accent']}; }}
    QLabel#cardTitle {{ font-family:"{font}"; }}
    '''
    if layout == 'grid':
        return qss + f'''
        QPushButton#moduleCard {{ border-top-color:{c['accent_ink']}; }}
        '''
    if layout == 'folio':
        return qss + f'''
        QPushButton#moduleCard {{ border:0; border-bottom:1px solid {c['border']}; }}
        QPushButton#hubShortcut {{ border-top:2px solid {c['accent_ink']}; }}
        '''
    if layout == 'right':
        return qss + '''
        QPushButton#hubShortcut { text-align:left; }
        '''
    if layout == 'left':
        return qss + f'''
        QPushButton#hubShortcut {{ background:{c['field']}; text-align:left; }}
        QPushButton#moduleCard {{ border-top:2px solid {c['accent_ink']}; }}
        '''
    return qss + f'''
    QFrame#hubWelcome {{ border-top:1px solid {c['border']}; border-bottom:1px solid {c['border']}; }}
    QPushButton#moduleCard {{ border:0; border-bottom:1px solid {c['accent_ink']}; }}
    '''
