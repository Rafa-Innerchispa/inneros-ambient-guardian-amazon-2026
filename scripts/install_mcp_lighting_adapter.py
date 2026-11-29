"""Install durable compact-profile lighting without modifying managed core source."""
import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path, record):
    temporary = path.with_suffix('.install-tmp')
    with temporary.open('w') as handle:
        json.dump(record, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.chmod(0o600)
    os.replace(temporary, path)


def install(args, *, root=None, platform=None, base=None, unit=None):
    root = root or Path(__file__).resolve().parents[1]
    source = root / 'integrations/mcp_small'
    names = ['capability_gateway_lighting.py', 'run_lighting_mcp.py']
    platform = platform or Path('/home/rlopez/inneros/inneros_core/platform')
    gateway = platform / 'inneros_core_runtime/capability_gateway.py'
    assert sha(gateway) == args.expected_gateway_sha, 'Managed gateway changed; review it first'
    assert args.owner_usernames and all(c.isalnum() or c in '.,@_+-' for c in args.owner_usernames)
    assert args.peer_mcp_url in {'', 'http://100.94.99.12:8112/mcp'}
    hashes = {name: sha(source / name) for name in names}
    for name in names:
        compile((source / name).read_text(), name, 'exec')
    version = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:20]
    base = base or Path('/home/rlopez/inneros/inneros_core/var/atlas-lighting-mcp')
    release = base / 'releases' / version
    unit = unit or Path.home() / '.config/systemd/user/ralfia-mcp-profile@chatgpt_compact.service.d'
    canonical = platform / 'scripts/run_mcp_runtime.py'
    canonical_startup = canonical.exists() and 'load_profile_extensions' in canonical.read_text()
    entrypoint = canonical if canonical_startup else release / 'run_lighting_mcp.py'
    receipt = base / 'installation.json'
    config = {
        '99-atlas-lighting-runtime.conf': '[Service]\nExecStart=\nExecStart=' + str(platform / 'venv/bin/python3') + ' ' + str(entrypoint) + '\n',
        '99-atlas-lighting-owner.conf': '[Service]\nEnvironment=ATLAS_LIGHTING_OWNER_USERNAMES=' + args.owner_usernames + '\n',
        '99-atlas-lighting-peer.conf': '[Service]\nEnvironment=ATLAS_LIGHTING_PEER_MCP_URL=' + args.peer_mcp_url + '\n',
    }
    if not args.apply:
        return {'apply': False, 'release': str(release), 'managed_gateway_modified': False,
                'canonical_startup': canonical_startup, 'installation': str(receipt)}
    old_umask = os.umask(0o077)
    try:
        backup = base / 'backups' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        backup.mkdir(parents=True, mode=0o700)
        prior = {}
        for name in config:
            path = unit / name
            prior[name] = path.exists()
            if path.exists():
                shutil.copy2(path, backup / name)
        prior['installation.json'] = receipt.exists()
        if receipt.exists():
            shutil.copy2(receipt, backup / 'installation.json')
        release.mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in names:
            target = release / name
            if target.exists():
                assert sha(target) == hashes[name], 'Existing release differs; never overwrite'
            else:
                shutil.copy2(source / name, target)
            target.chmod(0o600)
        # Persist identity/routing separately from disposable systemd overrides.
        # No OAuth token, bridge credential or Home Assistant password is copied.
        atomic_json(receipt, {'schema_version': 1, 'profile': 'chatgpt_compact',
                    'module': str(release / names[0]), 'sha256': hashes[names[0]],
                    'owner_usernames': args.owner_usernames, 'peer_mcp_url': args.peer_mcp_url})
        unit.mkdir(parents=True, exist_ok=True)
        for name, text in config.items():
            target = unit / name
            if canonical_startup:
                # Retire only our three legacy overrides after backing them up.
                # The canonical launcher now reads installation.json directly.
                target.unlink(missing_ok=True)
                continue
            temporary = target.with_suffix('.install-tmp')
            temporary.write_text(text)
            os.replace(temporary, target)
        assert sha(gateway) == args.expected_gateway_sha, 'Managed source was changed externally'
        result = {'release': str(release), 'adapter_sha256': hashes[names[0]],
                  'launcher_sha256': hashes[names[1]], 'managed_gateway_modified': False,
                  'gateway_sha256': args.expected_gateway_sha, 'backup': str(backup), 'prior': prior,
                  'services_restarted': False, 'canonical_startup': canonical_startup,
                  'installation': str(receipt)}
        atomic_json(backup / 'manifest.json', result)
        atomic_json(release / 'release.json', result)
        return result
    finally:
        os.umask(old_umask)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-gateway-sha', required=True)
    parser.add_argument('--owner-usernames', required=True)
    parser.add_argument('--peer-mcp-url', default='')
    parser.add_argument('--apply', action='store_true')
    print(json.dumps(install(parser.parse_args())))


if __name__ == '__main__':
    main()
