"""Install the bounded Nexxt worker and an owner-derived outlet map; no commands."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import inspect
import json
import os
import re
from pathlib import Path
import shutil
import subprocess


def prepare_owner_mapping(rows, existing=None):
    labels = {'pulpos': {'Pulpos', 'Enchufe Pulpos'}, 'tachos_negros': {'Tachos Negros'},
              'mini_lasers': {'Mini Lasers'}, 'fan01': {'Toma TV 01'}, 'fan02': {'Toma TV 02'}}
    mapping = existing
    if mapping is None:
        mapping = {}
        for target, names in labels.items():
            matches = [r for r in rows if r['name'] in names and r['manufacturer'] == 'Nexxt Solutions Home']
            if len(matches) != 1:
                raise ValueError('Nonunique owner fixture label')
            mapping[target] = {k: matches[0][k] for k in ('endpoint_id', 'name', 'manufacturer', 'model')}
    if not isinstance(mapping, dict) or not mapping or not set(mapping) <= set(labels):
        raise ValueError('Invalid owner mapping targets')
    ids = []
    for target, row in mapping.items():
        if set(row) != {'endpoint_id', 'name', 'manufacturer', 'model'}:
            raise ValueError('Invalid owner mapping fields')
        if row['name'] not in labels[target] or row['manufacturer'] != 'Nexxt Solutions Home' or row['model'] not in ('NHP-E610', '604S'):
            raise ValueError('Invalid owner mapping identity')
        if not re.fullmatch(r'amzn1\.alexa\.endpoint\.[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', row['endpoint_id']):
            raise ValueError('Invalid owner endpoint ID')
        ids.append(row['endpoint_id'])
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate owner endpoints')
    return mapping


def install(root: Path, *, apply: bool):
    source = root / 'integrations/nexxt_alexa/power_worker.py'
    code = source.read_bytes()
    compile(code, str(source), 'exec')
    digest = hashlib.sha256(code).hexdigest()
    base = Path.home() / 'inneros/inneros_core/var/atlas-lighting-mcp'
    release = base / 'nexxt/releases' / digest[:20]
    manifest = base / 'nexxt-power.json'
    if not apply:
        return {'apply': False, 'worker_sha256': digest, 'release': str(release), 'power_commands': 0}
    os.umask(0o077)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup = base / 'nexxt/backups' / stamp
    backup.mkdir(parents=True, mode=0o700)
    if manifest.exists(): shutil.copy2(manifest, backup / 'nexxt-power.json')
    # Use the catalog already read via the linked Alexa account. This program
    # reads/writes only metadata; no login, power or account API is called.
    prepare = 'import re\n' + inspect.getsource(prepare_owner_mapping) + '''
import json,os,shutil,sys
from pathlib import Path
base=Path('/config/.inneros-private')
source=base/'ALLEXA_VISUAL_INVENTORY_20261129.json'
path=base/'atlas-nexxt-power-map.json'
existing=json.loads(path.read_text()) if path.exists() else None
rows=[] if existing is not None else json.loads(source.read_text())['visual_devices']
mapping=prepare_owner_mapping(rows,existing)
if path.exists():shutil.copy2(path,base/('atlas-nexxt-power-map.before-'+sys.argv[1]+'.json'))
tmp=path.with_suffix('.tmp')
with tmp.open('w') as f:
 json.dump(mapping,f,indent=2);f.flush();os.fsync(f.fileno())
tmp.chmod(0o600);os.replace(tmp,path)
print(json.dumps({'targets':list(mapping),'power_commands':0}))
'''
    result = subprocess.run(['docker', 'exec', 'homeassistant', 'python', '-c', prepare, stamp],
                            capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise RuntimeError('Owner outlet mapping preparation failed; no provider enabled')
    targets = json.loads(result.stdout)['targets']
    release.mkdir(parents=True, mode=0o700, exist_ok=True)
    worker = release / 'power_worker.py'
    if worker.exists():
        if hashlib.sha256(worker.read_bytes()).hexdigest() != digest:
            raise RuntimeError('Immutable worker release changed')
    else:
        worker.write_bytes(code)
    worker.chmod(0o600)
    data = {'schema_version': 1, 'worker_source': str(worker), 'worker_sha256': digest, 'targets': targets}
    temp = manifest.with_suffix('.install-tmp')
    with temp.open('w') as handle:
        json.dump(data, handle, indent=2); handle.flush(); os.fsync(handle.fileno())
    temp.chmod(0o600); os.replace(temp, manifest)
    report = {'apply': True, 'worker_sha256': digest, 'release': str(release), 'backup': str(backup),
              'targets': targets, 'power_commands': 0, 'credentials_exported': False,
              'home_assistant_restarted': False, 'manifest': str(manifest)}
    (backup / 'receipt.json').write_text(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    print(json.dumps(install(Path(__file__).resolve().parents[1], apply=args.apply)))
