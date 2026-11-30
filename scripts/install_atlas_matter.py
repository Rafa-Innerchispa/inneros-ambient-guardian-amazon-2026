"""Install only the owner Pulpos Matter bridge. Default is a read-only plan."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request

NAME='inneros-atlas-matter-pulpos'
LABEL='ai.innerchispa.service=atlas-matter-pulpos'
PRE='atlas-matter-pulpos-preflight'

def run(args, **kwargs):
    return subprocess.run(args,check=True,capture_output=True,text=True,timeout=120,**kwargs)

def inspect(name):
    result=subprocess.run(['docker','inspect',name],capture_output=True,text=True,timeout=15)
    return json.loads(result.stdout)[0] if result.returncode==0 else None

def install(repo, apply=False):
    sha=run(['git','-C',str(repo),'rev-parse','HEAD']).stdout.strip()
    if run(['git','-C',str(repo),'status','--porcelain']).stdout.strip():
        raise RuntimeError('Release requires a clean committed checkout')
    base=Path.home()/'inneros/inneros_core/var/native-matter'
    data=base/'pulpos'
    token=Path.home()/'.config/ambient-guardian/skill-bridge.env'
    previous=inspect(NAME)
    if previous and previous['Config'].get('Labels',{}).get('ai.innerchispa.service')!='atlas-matter-pulpos':
        raise RuntimeError('Refusing to replace an unowned container')
    image='inneros-atlas-matter:'+sha[:12]
    report={'apply':apply,'commit':sha,'container':NAME,'image':image,'data':str(data),
            'frontend':'127.0.0.1:8283','matter_port':5540,'power_commands':0,
            'other_services_restarted':False,'commissioning_required':True}
    if not apply:return report
    if not token.is_file():raise RuntimeError('Official local bridge credential missing')
    os.umask(0o077)
    run(['docker','build','--network','none','-q','-t',image,str(repo/'integrations/matterbridge-atlas-dmx')])
    # Scope is this new service only. Save stopped data and exact prior image before replacing it.
    if previous:
        run(['docker','stop','-t','30',NAME])
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup=base/'backups'/stamp
    backup.mkdir(parents=True,mode=0o700)
    if data.exists():shutil.copytree(data,backup/'data')
    if previous:
        (backup/'container-private.json').write_text(json.dumps(previous,indent=2))
        (backup/'container-private.json').chmod(0o600)
    if previous:run(['docker','rm',NAME])
    for part in ['.matterbridge','.mattercert','Matterbridge']:
        (data/part).mkdir(parents=True,exist_ok=True,mode=0o700)
    mounts=[]
    for part in ['.matterbridge','.mattercert','Matterbridge']:
        mounts+=['--mount',f'type=bind,src={data}/{part},dst=/home/node/{part}']
    common=['docker','run','--user','1000:1000','--cap-drop','ALL','--security-opt','no-new-privileges']
    # Registration writes plugin metadata only. No network, token or physical actions.
    registration=run(common+['--rm','--network','none']+mounts+[image,'--homedir','/home/node','--add','/opt/matterbridge-atlas-dmx'])
    (backup/'registration-private.log').write_text(registration.stdout+registration.stderr)
    (backup/'registration-private.log').chmod(0o600)
    # The preflight was unpaired; it must not advertise alongside the production bridge.
    pre=inspect(PRE)
    if pre:
        if pre['Config']['Image']!='inneros-atlas-matter:test-20261130':
            raise RuntimeError('Unexpected preflight image; inspect before stopping')
        run(['docker','stop','-t','30',PRE])
    args=common+['--detach','--name',NAME,'--label',LABEL,'--restart','unless-stopped',
        '--network','host','--memory','512m','--cpus','0.5','--pids-limit','256',
        '--log-opt','max-size=10m','--log-opt','max-file=3']+mounts+[
        '--mount',f'type=bind,src={token},dst=/run/secrets/atlas-skill-bridge.env,readonly',
        image,'--homedir','/home/node','--docker','--bridge','--frontend','8283','--bind','127.0.0.1',
        '--port','5540','--mdnsinterface','enp2s0','--ipv4address','192.168.1.4','--novirtual',
        '--nosudo','--no-ansi','--logger','notice','--matterlogger','error','--delay','0','--fixed_delay','0']
    run(args)
    report['backup']=str(backup)
    report['image_id']=run(['docker','image','inspect','--format','{{.Id}}',image]).stdout.strip()
    report['health_ok']=False
    for _ in range(30):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8283/health',timeout=2) as response:
                report['health_ok']=response.status==200
            if report['health_ok']:break
        except OSError:pass
        time.sleep(1)
    (data/'release.json').write_text(json.dumps(report,indent=2))
    (data/'release.json').chmod(0o600)
    if not report['health_ok']:
        run(['docker','stop','-t','30',NAME])
        raise RuntimeError('New Matter service unhealthy; stopped. Preserve data and inspect backup for rollback.')
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    print(json.dumps(install(Path(__file__).resolve().parents[1],args.apply),indent=2))
