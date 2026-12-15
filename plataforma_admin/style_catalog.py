"""Identidades visuais globais. Os estilos compartilham os mesmos widgets."""
from copy import deepcopy

DEFAULT_STYLE = 'aurora'
STYLES = {
    'aurora': {
        'name': 'Aurora',
        'description': 'Painéis suaves, navegação compacta e destaque azul-violeta.',
        'dark': True,
        'appearance': {'dark_background': '#131622', 'light_background': '#edf0fa', 'accent': '#a8b4ff'},
        'palettes': {
            True: ('#202435', '#191d2b', '#171b29', '#edf1fc'),
            False: ('#ffffff', '#f5f6fc', '#e3e8f5', '#283249'),
        },
    },
    'atelie': {
        'name': 'Ateliê',
        'description': 'Tons quentes, navegação oliva e títulos com traço editorial.',
        'dark': False,
        'appearance': {'dark_background': '#22251f', 'light_background': '#f5f1e9', 'accent': '#9d543e'},
        'palettes': {
            True: ('#2c3028', '#252920', '#1c2019', '#eef0e6'),
            False: ('#fffdf8', '#fffaf3', '#e9e8da', '#343d32'),
        },
    },
    'distrito_neon': {
        'name': 'Distrito Neon',
        'description': 'Terminal cyberpunk em carvão e lima elétrica, com cabeçalhos e molduras técnicas.',
        'dark': True,
        'appearance': {'dark_background': '#10121b', 'light_background': '#eef1f7', 'accent': '#c9fc62'},
        'palettes': {
            True: ('#171820', '#242829', '#15151b', '#f0f2de'),
            False: ('#f8f9f0', '#e7ebdc', '#d8dfd2', '#23291c'),
        },
        'hub': 'grid',
        'chrome': ('#15151b', '#242829', '#242829'),
        'shape': (0, 0, 'Consolas', 700),
    },
    'codice_real': {
        'name': 'Códice Real',
        'description': 'Câmara de registros medieval com pergaminho, vinho e títulos serifados.',
        'dark': False,
        'appearance': {'dark_background': '#261e23', 'light_background': '#f3ead8', 'accent': '#78392e'},
        'palettes': {
            True: ('#382b2d', '#2d2327', '#23191f', '#fff1d8'),
            False: ('#fffaee', '#f0e1c4', '#e8d8bd', '#2c221b'),
        },
        'hub': 'folio',
        'chrome': ('#392725', '#542d36', '#492733'),
        'shape': (3, 3, 'Georgia', 400),
    },
    'orbita': {
        'name': 'Órbita',
        'description': 'Estação espacial em azul profundo, com pendências à direita.',
        'dark': True,
        'appearance': {'dark_background': '#0b1826', 'light_background': '#eaf3fb', 'accent': '#a5d6ff'},
        'palettes': {
            True: ('#14283b', '#1b344a', '#102031', '#edf6ff'),
            False: ('#f8fcff', '#dceaf6', '#d1e3f2', '#172f45'),
        },
        'hub': 'right',
        'chrome': ('#102031', '#183a56', '#122b43'),
        'shape': (13, 9, 'Segoe UI', 600),
    },
    'oficina_74': {
        'name': 'Oficina 74',
        'description': 'Painel industrial em chapa clara, com sinalização laranja e pendências à esquerda.',
        'dark': False,
        'appearance': {'dark_background': '#212522', 'light_background': '#f1efea', 'accent': '#a54514'},
        'palettes': {
            True: ('#2c322e', '#252a27', '#1b201e', '#f2f1e8'),
            False: ('#faf9f5', '#e5e5db', '#dcdfd4', '#202421'),
        },
        'hub': 'left',
        'chrome': ('#252a29', '#e5e5db', '#343b36'),
        'shape': (0, 0, 'Bahnschrift', 700),
    },
    'riviera_1930': {
        'name': 'Riviera 1930',
        'description': 'Art Déco em verde esmeralda e latão, com pendências centralizadas.',
        'dark': True,
        'appearance': {'dark_background': '#122c28', 'light_background': '#f1eee2', 'accent': '#f3d299'},
        'palettes': {
            True: ('#173a33', '#21473d', '#112723', '#fff4dc'),
            False: ('#fffbef', '#e6ecdf', '#d9e2d4', '#20382e'),
        },
        'hub': 'marquee',
        'chrome': ('#112723', '#284b3e', '#19382f'),
        'shape': (1, 2, 'Palatino Linotype', 400),
    },
    'costa_eletrica': {
        'name': 'Costa Elétrica',
        'description': 'Pôr do sol tropical em pêssego, rosa e violeta, com superfícies ameixa e títulos geométricos.',
        'dark': True,
        'appearance': {'dark_background': '#181123', 'light_background': '#fff0eb', 'accent': '#ff77b0'},
        'palettes': {
            True: ('#271c37', '#20162e', '#150e21', '#fff3fa'),
            False: ('#fffaf7', '#f8e5f2', '#eddbf1', '#39213d'),
        },
        'hub': 'grid',
        'chrome': ('#21142f', '#fff0eb', '#2d1d3d'),
        'shape': (14, 8, 'Bahnschrift', 700),
        'sunset': ('#ffbd80', '#bda4ff'),
    },
}


def normalize_style(value):
    return value if isinstance(value, str) and value in STYLES else DEFAULT_STYLE


def style_defaults(style):
    profile = STYLES[normalize_style(style)]
    return {'dark': profile['dark'], 'appearance': profile['appearance'].copy()}


def copy_profiles(profiles):
    return deepcopy(profiles) if isinstance(profiles, dict) else {}
