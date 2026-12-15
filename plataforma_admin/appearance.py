"""Preferências visuais globais e cores derivadas com contraste de leitura."""
import re

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)
from .style_catalog import DEFAULT_STYLE, STYLES, copy_profiles, normalize_style, style_defaults

DEFAULT_DARK_BACKGROUND = '#22242d'  # Painel principal da referência fornecida pelo usuário.
DEFAULT_LIGHT_BACKGROUND = '#f2f5fa'
DEFAULT_ACCENT = '#5b8cff'
DEFAULT_FONT_SCALE = 100
MIN_FONT_SCALE = 80
MAX_FONT_SCALE = 125


def normalize_font_scale(value):
    try:
        scale = int(value)
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_FONT_SCALE
    return scale if MIN_FONT_SCALE <= scale <= MAX_FONT_SCALE else DEFAULT_FONT_SCALE


def valid_color(value, fallback):
    return value.lower() if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value) else fallback


def luminance(value):
    color = QColor(value)
    def linear(v):
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    return sum(w * linear(v) for w, v in zip((.2126, .7152, .0722), (color.redF(), color.greenF(), color.blueF())))


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


def mix(a, b, amount):
    ca, cb = QColor(a), QColor(b)
    return QColor(*(round(x * (1 - amount) + y * amount) for x, y in
                    zip((ca.red(), ca.green(), ca.blue()), (cb.red(), cb.green(), cb.blue())))).name()


def text_on(background):
    candidates = ('#e9eef7', '#18263a')
    best = max(candidates, key=lambda c: contrast(c, background))
    return best if contrast(best, background) >= 4.5 else max(('#ffffff', '#000000'), key=lambda c: contrast(c, background))


def readable(color, background):
    if contrast(color, background) >= 4.5:
        return QColor(color).name()
    target = text_on(background)
    for amount in (.25, .5, .75, 1):
        candidate = mix(color, target, amount)
        if contrast(candidate, background) >= 4.5:
            return candidate
    return target


def colors(dark=True, background=None, accent=DEFAULT_ACCENT, interface_style=None):
    bg = valid_color(background, DEFAULT_DARK_BACKGROUND if dark else DEFAULT_LIGHT_BACKGROUND)
    accent = valid_color(accent, DEFAULT_ACCENT)
    is_dark = luminance(bg) < .25
    toward, away = ('#ffffff', '#000000') if is_dark else ('#000000', '#ffffff')
    surface = mix(bg, toward, .045 if is_dark else .025)
    field = mix(bg, away, .12 if is_dark else .65)
    deep = mix(bg, away, .3 if is_dark else .85)
    if bg == DEFAULT_DARK_BACKGROUND:
        surface, field, deep = '#252731', '#1d1f29', '#171923'
    profile = STYLES.get(interface_style)
    mode_key = 'dark_background' if dark else 'light_background'
    if profile and bg == profile['appearance'][mode_key]:
        surface, field, deep, fg = profile['palettes'][bool(dark)]
    else:
        fg = text_on(bg)
    def safe_surface(value):
        if contrast(fg, value) >= 4.5:
            return value
        target = '#000000' if luminance(fg) > .5 else '#ffffff'
        for amount in (.05, .10, .20, .40, 1):
            candidate = mix(value, target, amount)
            if contrast(fg, candidate) >= 4.5:
                return candidate
        return target
    surface, field, deep = (safe_surface(value) for value in (surface, field, deep))
    def readable_everywhere(value):
        for amount in (0, .25, .5, .75, 1):
            candidate = mix(value, fg, amount)
            if min(contrast(candidate, b) for b in (bg, surface, field, deep)) >= 4.5:
                return candidate
        return fg
    muted = readable_everywhere(mix(fg, bg, .30))
    last_bg = mix(surface, '#cf4167', .28 if is_dark else .16)
    result = dict(bg=bg, surface=surface, field=field, deep=deep, text=fg, muted=muted,
                border=mix(surface, fg, .22), accent=accent, accent_text=text_on(accent),
                selection=accent, selection_text=text_on(accent), last_bg=last_bg,
                last_text=text_on(last_bg), danger=readable_everywhere('#d6334f'),
                is_dark=is_dark, mode_dark=bool(dark))
    chrome = profile.get('chrome') if profile else None
    nav_bg = chrome[0] if chrome else '#354637' if interface_style == 'atelie' else field
    nav_text = text_on(nav_bg)
    nav_active = mix(nav_bg, nav_text, .14)
    hero_bg = mix(surface, '#64784f' if interface_style == 'atelie' else accent, .13)
    result.update(interface_style=interface_style, nav_bg=nav_bg, nav_text=nav_text,
                  nav_muted=readable(mix(nav_text, nav_bg, .25), nav_bg),
                  nav_active=nav_active, nav_active_text=readable(nav_text, nav_active),
                  hero_bg=hero_bg, hero_text=readable(fg, hero_bg),
                  hero_muted=readable(muted, hero_bg), accent_ink=readable_everywhere(accent))
    if chrome:
        result['chrome_accent'] = readable(accent, nav_bg)
    if sunset := (profile or {}).get('sunset'):
        result['sunset'] = (sunset[0], accent, sunset[1])
    if interface_style == 'distrito_neon':
        selection = mix(field, accent, .20 if is_dark else .35)
        result.update(border=mix(surface, accent if is_dark else fg, .30),
                      selection=selection, selection_text=text_on(selection))
    return result


class AppearanceDialog(QDialog):
    def __init__(self, dark, preferences, parent=None, interface_style=DEFAULT_STYLE, profiles=None,
                 font_scale=DEFAULT_FONT_SCALE):
        super().__init__(parent)
        self.setWindowTitle('Personalização da plataforma')
        self.setMinimumWidth(500)
        self.preferences = preferences.copy()
        self.interface_style = normalize_style(interface_style)
        self.profiles = copy_profiles(profiles)
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.style_combo = QComboBox()
        self.style_combo.setAccessibleName('Estilo da interface')
        for key, profile in STYLES.items():
            self.style_combo.addItem(profile['name'], key)
        self.style_combo.setCurrentIndex(self.style_combo.findData(self.interface_style))
        form.addRow('Estilo da interface', self.style_combo)
        self.style_description = QLabel(STYLES[self.interface_style]['description'])
        self.style_description.setObjectName('muted')
        self.style_description.setWordWrap(True)
        form.addRow('', self.style_description)
        self.mode = QComboBox()
        self.mode.addItems(['Escuro', 'Claro'])
        self.mode.setCurrentIndex(0 if dark else 1)
        form.addRow('Modo', self.mode)
        self.font_scale = QSpinBox()
        self.font_scale.setRange(MIN_FONT_SCALE, MAX_FONT_SCALE)
        self.font_scale.setSingleStep(5)
        self.font_scale.setSuffix('%')
        self.font_scale.setValue(normalize_font_scale(font_scale))
        self.font_scale.setToolTip('Tamanho do texto em todos os módulos. 100% é o tamanho padrão.')
        form.addRow('Escala das fontes', self.font_scale)
        self.fields = {}
        for key, label, default in (('dark_background', 'Fundo escuro', DEFAULT_DARK_BACKGROUND),
                                    ('light_background', 'Fundo claro', DEFAULT_LIGHT_BACKGROUND),
                                    ('accent', 'Destaque', DEFAULT_ACCENT)):
            default = STYLES[self.interface_style]['appearance'][key]
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            field = QLineEdit(valid_color(preferences.get(key), default))
            field.setMaxLength(7)
            field.setAccessibleName(label)
            field.setMaximumWidth(110)
            self.fields[key] = field
            layout.addWidget(field)
            choose = QPushButton('Escolher…')
            choose.clicked.connect(lambda checked=False, k=key: self.choose_color(k))
            layout.addWidget(choose)
            reset = QPushButton('Padrão')
            reset.clicked.connect(lambda checked=False, f=field, k=key:
                                 f.setText(STYLES[self.interface_style]['appearance'][k]))
            layout.addWidget(reset)
            form.addRow(label, row)
            field.textChanged.connect(self.update_preview)
        box.addLayout(form)
        self.preview = QLabel()
        self.preview.setMinimumHeight(96)
        box.addWidget(self.preview)
        self.restore_style_button = QPushButton('Restaurar as cores padrão deste estilo')
        self.restore_style_button.clicked.connect(self.restore_style_defaults)
        box.addWidget(self.restore_style_button)
        self.message = QLabel('')
        self.message.setWordWrap(True)
        box.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('Salvar')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancelar')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.mode.currentIndexChanged.connect(self.update_preview)
        self.style_combo.currentIndexChanged.connect(self.change_style)
        self.update_preview()

    def current_profile(self):
        return {'dark': self.mode.currentIndex() == 0,
                'appearance': {key: field.text().lower() for key, field in self.fields.items()}}

    def load_profile(self, state):
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(0 if state['dark'] else 1)
        self.mode.blockSignals(False)
        defaults = STYLES[self.interface_style]['appearance']
        for key, field in self.fields.items():
            field.blockSignals(True)
            field.setText(valid_color(state.get('appearance', {}).get(key), defaults[key]))
            field.blockSignals(False)
        self.style_description.setText(STYLES[self.interface_style]['description'])
        self.message.clear()
        self.update_preview()

    def change_style(self):
        self.profiles[self.interface_style] = self.current_profile()
        self.interface_style = self.style_combo.currentData()
        self.load_profile(self.profiles.get(self.interface_style, style_defaults(self.interface_style)))

    def restore_style_defaults(self):
        self.load_profile(style_defaults(self.interface_style))

    def choose_color(self, key):
        value = QColorDialog.getColor(QColor(self.fields[key].text()), self, 'Escolher cor')
        if value.isValid():
            self.fields[key].setText(value.name())

    def update_preview(self):
        if not hasattr(self, 'preview'):
            return
        dark = self.mode.currentIndex() == 0
        preview = appearance_preview(self.interface_style, dark, self.current_profile()['appearance'])
        self.preview.setText(preview['text'])
        self.preview.setStyleSheet(
            f'background:{preview["bg"]};color:{preview["fg"]};border:1px solid {preview["border"]};'
            f'border-radius:{preview["radius"]}px;padding:14px;font-family:"{preview["font"]}"')

    def accept(self):
        if any(not re.fullmatch(r'#[0-9a-fA-F]{6}', field.text()) for field in self.fields.values()):
            self.message.setText('Informe cores no formato #RRGGBB.')
            return
        self.preferences = {key: field.text().lower() for key, field in self.fields.items()}
        self.profiles[self.interface_style] = self.current_profile()
        super().accept()


def appearance_preview(style, dark, preferences):
    c = colors(dark, preferences['dark_background' if dark else 'light_background'],
               preferences['accent'], style)
    profile = STYLES[style]
    radius, _, font, _ = profile.get('shape', (12, 7, 'Georgia' if style == 'atelie' else 'Segoe UI', 400))
    chrome = profile.get('chrome')
    bg = chrome[2 if dark else 1] if chrome else c['bg']
    return dict(text=f'{profile["name"]}\nExemplo de leitura · Personalização global',
                bg=bg, fg=text_on(bg) if chrome else c['text'],
                border=c['border'], radius=radius, font=font)
