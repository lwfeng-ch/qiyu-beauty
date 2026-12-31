"""Release manifest stays useful without exposing credentials or raw model text."""
import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[3] / 'scripts' / 'release-manifest.py'
SPEC = importlib.util.spec_from_file_location('qiyu_release_manifest', SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_extract_test_summary_reads_passed_counts(tmp_path):
    log = tmp_path / 'pytest.log'
    log.write_text('................................ [100%]\n355 passed in 12.3s\n', encoding='utf-8')
    assert MODULE.extract_test_summary(log) == {'passed': 355, 'failed': 0, 'raw': '355 passed in 12.3s'}


def test_manifest_redacts_secrets_and_declares_demo_boundaries():
    manifest = MODULE.build_manifest(
        head='abc123', origin='abc123', web_url='http://127.0.0.1:5190/',
        api_url='http://127.0.0.1:8030', services=[],
        test_logs=[], environment={'MODEL_API_KEY': 'secret-value', 'QIYU_COPILOT_MODE': 'live'},
    )
    assert manifest['commit']['head'] == 'abc123'
    assert manifest['dataMode'] == 'synthetic'
    assert manifest['assistantMode'] == 'live'
    assert 'secret-value' not in str(manifest)
    assert 'realPayment' in manifest['boundaries']
    assert 'platformOAuth' in manifest['boundaries']


def test_manifest_includes_service_identity_without_command_line_secrets():
    manifest = MODULE.build_manifest(
        head='abc123', origin='def456', web_url='http://127.0.0.1:5190/',
        api_url='http://127.0.0.1:8030',
        services=[{'name': 'api', 'port': 8030, 'pid': 1234, 'startedAt': '2027-01-01T00:00:00Z'}],
        test_logs=[], environment={},
    )
    assert manifest['services'][0]['pid'] == 1234
    assert manifest['services'][0]['port'] == 8030
    assert manifest['commit']['origin'] == 'def456'
    assert manifest['commit']['aheadBehind'] == 'unknown'
