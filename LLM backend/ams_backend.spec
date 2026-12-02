# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('web.config', '.'),
        ('Module_Router.txt', '.'),
        ('SLA_SERVICE_README.md', '.'),
        ('requirements.txt', '.'),
        ('models', 'models'),
        ('routers', 'routers'),
        ('services', 'services'),
        ('data', 'data'),
        ('logs', 'logs'),
        ('tests', 'tests'),
        ('scratch', 'scratch'),
    ],
    hiddenimports=[
        'uvicorn',
        'uvicorn.logging',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
        'models',
        'models.schemas',
        'routers',
        'routers.auth',
        'routers.chat',
        'routers.sla',
        'routers.tickets',
        'services',
        'services.chat_orchestrator',
        'services.chat_service',
        'services.classification_config',
        'services.classification_service',
        'services.draft_recommendations',
        'services.guardrails',
        'services.read_only_planner',
        'services.similar_ticket_service',
        'services.similar_ticket_sync',
        'services.similar_ticket_vectors',
        'services.sla_monitor_service',
        'services.sla_reminder_store',
        'services.sla_scheduler',
        'services.ticket_creator_service',
        'services.ticket_evidence_answer',
        'services.ticket_index_metadata',
        'services.ticket_insights',
        'query_engine',
        'ams_api',
        'config',
        'Module_Router',
        'ticket_filter',
        'run_scheduler',
        'pyi_env_hook',
        'google.genai',
        'google.genai.types',
        'google.generativeai',
        'zoneinfo',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['pyi_env_hook.py'],
    excludes=[
        'venv',
        '.venv',
        '__pycache__',
        'build',
        'dist',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ams_backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# Post-build hook: Ensure dist/ directory contains web.config and runtime directories
import os
import shutil

dist_dir = os.path.abspath('dist')
os.makedirs(dist_dir, exist_ok=True)
os.makedirs(os.path.join(dist_dir, 'logs'), exist_ok=True)
os.makedirs(os.path.join(dist_dir, 'data'), exist_ok=True)
if os.path.exists('web.config'):
    shutil.copy2('web.config', os.path.join(dist_dir, 'web.config'))

