"""Installer persistence and selective ownership; no services or hardware touched."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('lighting_installer', ROOT / 'scripts/install_mcp_lighting_adapter.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


@pytest.fixture
def fixture(tmp_path):
    root = tmp_path / 'repo'
    source = root / 'integrations/mcp_small'
    source.mkdir(parents=True)
    for name in ['capability_gateway_lighting.py', 'run_lighting_mcp.py']:
        (source / name).write_text('# installed lighting source\n')
    platform = tmp_path / 'platform'
    (platform / 'inneros_core_runtime').mkdir(parents=True)
    (platform / 'scripts').mkdir()
    (platform / 'scripts/run_mcp_runtime.py').write_text('load_profile_extensions()\n')
    gateway = platform / 'inneros_core_runtime/capability_gateway.py'
    gateway.write_text('# fleet managed; must remain identical\n')
    unit = tmp_path / 'systemd/compact.service.d'
    unit.mkdir(parents=True)
    (unit / 'zz-canonical-oauth-resource.conf').write_text('RESOURCE=preserve\n')
    args = SimpleNamespace(expected_gateway_sha=hashlib.sha256(gateway.read_bytes()).hexdigest(),
                           owner_usernames='fixture-owner', peer_mcp_url='', apply=True)
    paths = {'root': root, 'platform': platform, 'base': tmp_path / 'var/atlas-lighting-mcp', 'unit': unit}
    return args, paths, gateway


def test_installer_persists_owner_and_peer_without_touching_managed_core_or_other_dropins(fixture):
    args, paths, gateway = fixture
    args.peer_mcp_url = 'http://100.94.99.12:8112/mcp'
    result = installer.install(args, **paths)
    receipt = json.loads(Path(result['installation']).read_text())
    assert receipt['owner_usernames'] == args.owner_usernames
    assert receipt['peer_mcp_url'] == args.peer_mcp_url
    assert result['canonical_startup'] is True
    assert result['services_restarted'] is False
    assert installer.sha(gateway) == args.expected_gateway_sha
    assert (paths['unit'] / 'zz-canonical-oauth-resource.conf').read_text() == 'RESOURCE=preserve\n'
    assert not (paths['unit'] / '99-atlas-lighting-runtime.conf').exists()
    assert Path(result['installation']).stat().st_mode & 0o777 == 0o600


def test_reinstallation_preserves_rollback_and_same_immutable_release(fixture):
    args, paths, _ = fixture
    first = installer.install(args, **paths)
    second = installer.install(args, **paths)
    assert first['release'] == second['release']
    assert (Path(second['backup']) / 'installation.json').exists()
    assert second['prior']['installation.json'] is True


def test_old_runtime_uses_previous_launcher_until_core_upgrade(fixture):
    args, paths, _ = fixture
    (paths['platform'] / 'scripts/run_mcp_runtime.py').write_text('# previous runtime\n')
    result = installer.install(args, **paths)
    assert result['canonical_startup'] is False
    assert 'run_lighting_mcp.py' in (paths['unit'] / '99-atlas-lighting-runtime.conf').read_text()
    assert Path(result['installation']).exists()


def test_dry_run_never_creates_installation(fixture):
    args, paths, _ = fixture
    args.apply = False
    installer.install(args, **paths)
    assert not paths['base'].exists()


def test_wrong_core_sha_does_not_mutate_configuration(fixture):
    args, paths, _ = fixture
    args.expected_gateway_sha = '0' * 64
    with pytest.raises(AssertionError):
        installer.install(args, **paths)
    assert not paths['base'].exists()
