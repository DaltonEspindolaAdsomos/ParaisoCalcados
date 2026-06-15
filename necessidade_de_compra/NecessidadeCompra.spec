# -*- mode: python ; coding: utf-8 -*-
import os
import dash
import dash_bootstrap_components

block_cipher = None

# Localiza os assets do Dash e DBC que precisam ser incluídos
dash_dir = os.path.dirname(dash.__file__)
dbc_dir  = os.path.dirname(dash_bootstrap_components.__file__)

a = Analysis(
    ['run_dashboard.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        # Assets do Dash (JS, CSS, ícones)
        (os.path.join(dash_dir, 'dcc'),        'dash/dcc'),
        (os.path.join(dash_dir, 'html'),       'dash/html'),
        (os.path.join(dash_dir, 'dash_table'), 'dash/dash_table'),
        (os.path.join(dash_dir, 'assets'),     'dash/assets'),
        # Assets do Dash Bootstrap Components
        (dbc_dir, 'dash_bootstrap_components'),
        # SQL e arquivos do projeto
        ('src/queries/necessidade_compra.sql', 'src/queries'),
        ('.env', '.'),
    ],
    hiddenimports=[
        'dash',
        'dash.dcc',
        'dash.html',
        'dash.dash_table',
        'dash._callback',
        'dash._get_app',
        'dash.exceptions',
        'dash_bootstrap_components',
        'plotly',
        'plotly.graph_objects',
        'pandas',
        'numpy',
        'sqlalchemy',
        'sqlalchemy.dialects.postgresql',
        'psycopg2',
        'psycopg2.extensions',
        'openpyxl',
        'flask',
        'werkzeug',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='NecessidadeCompra',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,   # True = mostra janela de terminal (útil para ver erros)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='NecessidadeCompra',
)
