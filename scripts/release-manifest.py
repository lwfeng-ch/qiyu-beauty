"""Create a local, credential-free release manifest for the QIYU demo.

The manifest is intentionally a snapshot of local readiness. It does not claim
that external platforms accepted a post, that payment is connected, or that
synthetic data is production data.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
BOUNDARIES = [
    'syntheticDataOnly',
    'realPayment',
    'platformOAuth',
    'externalPublishing',
    'modelCredentialsRemainServerSide',
]


def _run(command: list[str], *, cwd: Path = ROOT) -> str:
    try:
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    except OSError:
        return ''
    return result.stdout.strip()


def extract_test_summary(path: Path | str) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.exists():
        return {'passed': 0, 'failed': 0, 'raw': ''}
    text = file_path.read_text(encoding='utf-8', errors='replace')
    matches = list(re.finditer(r'(?P<passed>\d+) passed(?:, (?P<failed>\d+) failed)?(?:[^\n]*)', text))
    if not matches:
        return {'passed': 0, 'failed': 0, 'raw': ''}
    match = matches[-1]
    raw = match.group(0).strip()
    return {
        'passed': int(match.group('passed')),
        'failed': int(match.group('failed') or 0),
        'raw': raw,
    }


def _safe_environment(environment: dict[str, Any]) -> dict[str, str]:
    allowed = {'QIYU_COPILOT_MODE', 'MODEL_MODE', 'MODEL_NAME'}
    return {key: str(value)[:120] for key, value in environment.items() if key in allowed}


def build_manifest(
    *,
    head: str,
    origin: str,
    web_url: str,
    api_url: str,
    services: list[dict[str, Any]],
    test_logs: list[Path | str],
    environment: dict[str, Any],
    seed_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    summaries = {}
    for raw_path in test_logs:
        path = Path(raw_path)
        summaries[path.stem] = extract_test_summary(path)
    mode = str(environment.get('QIYU_COPILOT_MODE') or 'local').lower()
    return {
        'generatedAt': datetime.now(timezone.utc).isoformat(),
        'commit': {
            'head': head or None,
            'origin': origin or None,
            'aheadBehind': None if not head or not origin else ('0/0' if head == origin else 'unknown'),
        },
        'services': services,
        'urls': {'web': web_url, 'api': api_url},
        'dataMode': 'synthetic',
        'assistantMode': 'live' if mode == 'live' else 'local',
        'testSummary': summaries,
        'seedSummary': seed_summary or {
            'dataset': 'synthetic',
            'roles': 0,
            'stores': 0,
            'seedModules': [],
            'idempotent': True,
        },
        'boundaries': BOUNDARIES,
    }


def _service_identity(name: str, port: int) -> dict[str, Any]:
    service: dict[str, Any] = {'name': name, 'port': port, 'pid': None, 'startedAt': None, 'reachable': False}
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.5):
            service['reachable'] = True
    except OSError:
        pass
    if os.name == 'nt':
        script = (
            f"$c=Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue "
            "| Select-Object -First 1; if($c){$p=Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue; "
            "if($p){Write-Output ($p.Id.ToString()+'|'+$p.StartTime.ToUniversalTime().ToString('o'))}}"
        )
        result = _run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', script])
        if '|' in result:
            pid, started = result.split('|', 1)
            try:
                service['pid'] = int(pid)
            except ValueError:
                pass
            service['startedAt'] = started
    return service


def _health(api_url: str) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(api_url.rstrip('/') + '/health', timeout=2) as response:
            payload = json.loads(response.read().decode('utf-8'))
            return {key: payload.get(key) for key in ('application', 'mode', 'assistant') if key in payload}
    except (OSError, ValueError, urllib.error.URLError):
        return {}


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description='Write a local QIYU release manifest')
    parser.add_argument('--web-url', default='http://127.0.0.1:5190/')
    parser.add_argument('--api-url', default='http://127.0.0.1:8030')
    parser.add_argument('--output', default=str(ROOT / 'runtime' / 'release-manifest.json'))
    args = parser.parse_args()

    head = _run(['git', 'rev-parse', 'HEAD'])
    origin = _run(['git', 'rev-parse', 'origin/main'])
    logs = [
        ROOT / 'runtime' / 'logs' / 'ai-completion-full.log',
        ROOT / 'runtime' / 'logs' / 'ai-completion-focused.log',
        ROOT / 'runtime' / 'logs' / 'ai-completion-build.log',
        ROOT / 'runtime' / 'logs' / 'assistant-full.log',
        ROOT / 'runtime' / 'logs' / 'assistant-focused.log',
        ROOT / 'runtime' / 'logs' / 'ui-end-build.log',
        ROOT / 'runtime' / 'logs' / 'p1-focused.log',
        ROOT / 'runtime' / 'logs' / 'p1-ui-build.log',
        ROOT / 'runtime' / 'logs' / 'p1-full.log',
        ROOT / 'runtime' / 'logs' / 'p2p3-focused.log',
        ROOT / 'runtime' / 'logs' / 'p2p3-ui-build.log',
    ]
    environment = {
        'QIYU_COPILOT_MODE': os.getenv('QIYU_COPILOT_MODE', ''),
        'MODEL_MODE': os.getenv('MODEL_MODE', ''),
        'MODEL_NAME': os.getenv('MODEL_NAME', ''),
    }
    health = _health(args.api_url)
    if not environment['QIYU_COPILOT_MODE'] and health.get('assistant'):
        environment['QIYU_COPILOT_MODE'] = str(health['assistant'])
    seed_summary_path = ROOT / 'runtime' / 'demo-seed-summary.json'
    seed_summary: dict[str, Any] | None = None
    if seed_summary_path.exists():
        try:
            payload = json.loads(seed_summary_path.read_text(encoding='utf-8-sig'))
            if isinstance(payload, dict):
                seed_summary = payload
        except (OSError, ValueError):
            seed_summary = None
    manifest = build_manifest(
        head=head,
        origin=origin,
        web_url=args.web_url,
        api_url=args.api_url,
        services=[_service_identity('api', 8030), _service_identity('web', 5190)],
        test_logs=logs,
        environment=environment,
        seed_summary=seed_summary,
    )
    manifest['health'] = health
    performance_path = ROOT / 'runtime' / 'performance-smoke.json'
    browser_path = ROOT / 'runtime' / 'e2e' / 'ai-completion-browser-report.json'
    p1_browser_path = ROOT / 'runtime' / 'e2e' / 'p1-browser-report.json'
    p1_openapi_path = ROOT / 'runtime' / 'openapi-p1-snapshot.json'
    p1_refresh_path = ROOT / 'runtime' / 'p1-api-refresh.json'
    p2p3_browser_path = ROOT / 'runtime' / 'e2e' / 'p2p3-browser-report.json'
    performance = _read_json(performance_path)
    browser = _read_json(browser_path)
    p1_browser = _read_json(p1_browser_path)
    p1_openapi = _read_json(p1_openapi_path)
    p1_refresh = _read_json(p1_refresh_path)
    p2p3_browser = _read_json(p2p3_browser_path)
    manifest['evidence'] = {
        'performanceSmoke': {
            'path': 'runtime/performance-smoke.json',
            'ok': bool(performance.get('ok')),
            'measurements': [
                {'name': row.get('name'), 'p95Ms': row.get('p95Ms'), 'ok': row.get('ok')}
                for row in performance.get('measurements', []) if isinstance(row, dict)
            ],
        },
        'browserReport': {
            'path': 'runtime/e2e/ai-completion-browser-report.json',
            'scenarios': [
                {'id': row.get('id'), 'status': row.get('status'), 'pageErrors': row.get('pageErrors', [])}
                for row in browser.get('scenarios', []) if isinstance(row, dict)
            ],
            'latestApiRerun': browser.get('latestApiRerun'),
        },
        'p1BrowserReport': {
            'path': 'runtime/e2e/p1-browser-report.json',
            'ok': bool(p1_browser.get('ok', p1_browser.get('allPassed'))),
            'scenarios': p1_browser.get('scenarios', p1_browser.get('checks', [])),
        },
        'p1OpenApiSnapshot': {
            'path': 'runtime/openapi-p1-snapshot.json',
            'allRequiredPresent': bool(p1_openapi.get('allRequiredPresent')),
            'routes': p1_openapi.get('routes', p1_openapi.get('requiredRoutes', [])),
            'health': p1_openapi.get('health'),
        },
        'p1ApiRefresh': {
            'path': 'runtime/p1-api-refresh.json',
            'health': p1_refresh.get('health'),
            'routes': p1_refresh.get('routes', []),
        },
        'p2p3BrowserReport': {
            'path': 'runtime/e2e/p2p3-browser-report.json',
            'ok': bool(p2p3_browser.get('ok', p2p3_browser.get('allPassed'))),
            'scenarios': p2p3_browser.get('scenarios', p2p3_browser.get('checks', [])),
        },
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'已生成本机发布清单：{output}')
    print(f"Web {args.web_url} | API {args.api_url} | 助手模式 {manifest['assistantMode']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
