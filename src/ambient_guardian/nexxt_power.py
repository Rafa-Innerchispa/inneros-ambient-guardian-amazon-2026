"""Owner-installed Nexxt power provider, independent of DMX and Kasa outlets."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess

TARGETS = frozenset({'pulpos', 'tachos_negros', 'mini_lasers', 'fan01', 'fan02'})
DEFAULT_MANIFEST = Path.home() / 'inneros/inneros_core/var/atlas-lighting-mcp/nexxt-power.json'


class NexxtPowerBridge:
    def __init__(self, manifest_path=None, run=subprocess.run):
        self.explicit_path = manifest_path is not None
        raw = os.getenv('ATLAS_NEXXT_POWER_MANIFEST') if manifest_path is None else str(manifest_path)
        self.path = DEFAULT_MANIFEST if raw is None else (Path(raw).expanduser() if raw else None)
        self.run = run

    @property
    def configured(self):
        return bool(self.targets)

    @property
    def targets(self):
        if not self.explicit_path and os.getenv('ATLAS_NEXXT_POWER_MANIFEST') == '':
            return frozenset()
        if self.path is None or not self.path.is_file():
            return frozenset()
        try:
            data = json.loads(self.path.read_text())
            targets = data.get('targets')
            if not isinstance(targets, list) or not targets or set(targets) - TARGETS or len(targets) != len(set(targets)):
                return frozenset()
            return frozenset(targets)
        except (OSError, ValueError, TypeError):
            return frozenset()

    def handles(self, target):
        targets = self.targets
        return target in targets or target == 'holo_fans' and {'fan01', 'fan02'} <= targets

    def _call(self, request):
        if not self.configured:
            return {'ok': False, 'verified': False, 'reason': 'Nexxt owner mapping not installed', 'entities': []}
        try:
            info = self.path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError('unsafe_manifest')
            manifest = json.loads(self.path.read_text())
            if set(manifest) != {'schema_version', 'worker_source', 'worker_sha256', 'targets'} or manifest['schema_version'] != 1:
                raise ValueError('invalid_manifest')
            source = Path(manifest['worker_source'])
            if source.is_symlink() or source.stat().st_mode & 0o022 or source.stat().st_uid != os.getuid():
                raise ValueError('unsafe_worker_source')
            code = source.read_bytes()
            if hashlib.sha256(code).hexdigest() != manifest['worker_sha256']:
                raise ValueError('worker_checksum_mismatch')
            # Fixed argv, no shell, no arbitrary container/path/command from callers.
            # Only SHA-verified installed source is executable; JSON request is stdin.
            result = self.run(['docker', 'exec', '-i', 'homeassistant', 'python', '-c', code.decode()],
                              input=json.dumps(request), capture_output=True, text=True, timeout=11)
            if result.returncode != 0:
                raise RuntimeError('worker_unavailable')
            data = json.loads(result.stdout)
            if not isinstance(data, dict):
                raise ValueError('worker_response')
            return data
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return {'ok': False, 'verified': False, 'entities': [], 'provider': 'nexxt_via_alexa',
                    'reason': 'Nexxt provider unavailable; no automatic retry',
                    'dmx_changed': False, 'physical_light_verified': False}

    def inspect(self, target):
        if not self.handles(target):
            return {'ok': False, 'verified': False, 'entities': [], 'reason': 'unmapped Nexxt target'}
        return self._call({'action': 'status', 'target': target})

    def status(self):
        return self._call({'action': 'status'}) if self.configured else {'ok': False, 'entities': []}

    def control(self, target, *, turn_on):
        if not self.handles(target) or type(turn_on) is not bool:
            return {'ok': False, 'verified': False, 'entities': [], 'reason': 'explicit mapped power action required'}
        return self._call({'action': 'power', 'target': target, 'turn_on': turn_on})
