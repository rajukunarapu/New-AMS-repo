# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import shutil


backend_dir = Path(SPECPATH).resolve()

a = Analysis(
    [str(backend_dir / 'main.py')],
    pathex=[str(backend_dir)],
    binaries=[],
    datas=[
        (str(backend_dir / source), destination)
        for source, destination in [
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
        ]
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
        'services.conversation_store',
        'services.draft_recommendations',
        'services.guardrails',
        'services.llm_context',
        'services.llm_usage',
        'services.read_only_planner',
        'services.similar_ticket_service',
        'services.similar_ticket_sync',
        'services.similar_ticket_vectors',
        'services.sla_monitor_service',
        'services.sla_reminder_store',
        'services.sla_scheduler',
        'services.tabular_analysis',
        'services.ticket_creator_service',
        'services.ticket_evidence_answer',
        'services.ticket_index_metadata',
        'services.ticket_presentation',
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
    runtime_hooks=[str(backend_dir / 'pyi_env_hook.py')],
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

# Prepare the IIS deployment files beside the executable.
dist_dir = Path(DISTPATH).resolve()
(dist_dir / 'logs').mkdir(parents=True, exist_ok=True)
(dist_dir / 'data').mkdir(parents=True, exist_ok=True)
web_config = backend_dir / 'web.config'
deployment_config = dist_dir / web_config.name
if web_config.resolve() != deployment_config.resolve():
    shutil.copy2(web_config, deployment_config)
