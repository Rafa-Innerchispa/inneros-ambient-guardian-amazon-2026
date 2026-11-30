import { randomUUID } from 'node:crypto';
import { readFile, mkdir, writeFile, rename } from 'node:fs/promises';
import { dirname } from 'node:path';
import { hsvToHex, hexToHsv, xyToHex, miredToHex, integer } from './color.js';

export const API = 'http://127.0.0.1:8794/api/lighting/';
export const DEFAULT_STATE = Object.freeze({ on:false, level:64, lastLevel:64, rgb:'#ffffff', hue:0, saturation:0 });

export async function readBridgeToken(path='/run/secrets/atlas-skill-bridge.env') {
  const content=await readFile(path,'utf8');
  const match=content.match(/^(?:export\s+)?AMBIENT_GUARDIAN_SKILL_BRIDGE_TOKEN=(.*)$/m);
  let token=match?.[1]?.trim() || '';
  if ((token.startsWith('"') && token.endsWith('"')) || (token.startsWith("'") && token.endsWith("'"))) token=token.slice(1,-1);
  if (!token || /[\r\n]/.test(token)) throw new Error('Atlas bridge credential is not configured');
  return token;
}

export class AtlasDmxClient {
  constructor(token, fetcher=fetch) { if (!token) throw new Error('Missing bridge credential'); this.token=token; this.fetcher=fetcher; }
  async apply(rgb, brightness) {
    if (!/^#[0-9a-f]{6}$/i.test(rgb)) throw new RangeError('Invalid RGB color');
    integer(brightness,1,255,'brightness');
    const requestId='matter-pulpos-'+randomUUID();
    const response=await this.fetcher(API+'dmx', {
      method:'POST', headers:{'Content-Type':'application/json','X-Ambient-Skill-Bridge':this.token},
      body:JSON.stringify({target:'pulpos',color:rgb.toLowerCase(),brightness,request_id:requestId}),
      signal:AbortSignal.timeout(6000), redirect:'error',
    });
    if (!response.ok) throw new Error(`Atlas DMX HTTP ${response.status}`);
    const result=await response.json();
    if (result.ok!==true || result.engine_accepted!==true || result.power_switches_changed!==false || result.target!=='pulpos') {
      throw new Error('Atlas did not verify DMX acceptance with unchanged power');
    }
    return {requestId,physicalOutputVerified:false};
  }
  async reachable() {
    const response=await this.fetcher(API+'status', {headers:{'X-Ambient-Skill-Bridge':this.token},
      signal:AbortSignal.timeout(6000),redirect:'error'});
    if (!response.ok) return false;
    const result=await response.json();
    return result.dmx?.engine?.reachable===true && result.fixtures?.pulpos?.power_state==='on' && result.fixtures?.pulpos?.power_state_fresh===true;
  }
}

export class PulposController {
  constructor(client, statePath) { this.client=client; this.statePath=statePath; this.state={...DEFAULT_STATE}; this.queue=Promise.resolve(); }
  async load() {
    if (!this.statePath) return;
    try {
      const state=JSON.parse(await readFile(this.statePath,'utf8'));
      if (typeof state.on!=='boolean' || !/^#[0-9a-f]{6}$/i.test(state.rgb)) throw new Error('Invalid saved state');
      integer(state.level,0,254,'saved level');integer(state.lastLevel,1,254,'saved last level');
      this.state={...state,...hexToHsv(state.rgb)};
    } catch(error) { if (error.code!=='ENOENT') throw new Error('Saved Pulpos state is invalid'); }
    // Loading state never sends a command or replays an old physical action.
  }
  async save(state) {
    if (!this.statePath) return;
    await mkdir(dirname(this.statePath),{recursive:true,mode:0o700});
    const temp=this.statePath+'.tmp';
    await writeFile(temp,JSON.stringify(state)+'\n',{mode:0o600}); await rename(temp,this.statePath);
  }
  command(name, request={}) {
    const job=this.queue.then(async()=>{
      const next={...this.state};
      switch(name) {
        case 'on': next.on=true; next.level=next.level||next.lastLevel; break;
        case 'off': next.on=false; break;
        case 'toggle': next.on=!next.on; if(next.on) next.level=next.level||next.lastLevel; break;
        case 'moveToLevel': case 'moveToLevelWithOnOff':
          next.level=integer(request.level,0,254,'level');
          if (next.level>0) next.lastLevel=next.level;
          if (name==='moveToLevelWithOnOff') next.on=next.level>0;
          if (next.level===0) next.on=false;
          break;
        case 'moveToHueAndSaturation':
          next.rgb=hsvToHex(request.hue,request.saturation); next.on=true; break;
        case 'moveToHue':next.rgb=hsvToHex(request.hue,next.saturation); next.on=true; break;
        case 'moveToSaturation':next.rgb=hsvToHex(next.hue,request.saturation); next.on=true; break;
        case 'moveToColor':next.rgb=xyToHex(request.colorX,request.colorY); next.on=true; break;
        case 'moveToColorTemperature':next.rgb=miredToHex(request.colorTemperatureMireds); next.on=true; break;
        default: throw new Error('Unsupported Matter lighting command');
      }
      if (next.on && next.level===0) next.level=next.lastLevel;
      Object.assign(next,hexToHsv(next.rgb));
      const result=await this.client.apply(next.on?next.rgb:'#000000',next.on?Math.max(1,Math.round(next.level*255/254)):1);
      await this.save(next); this.state=next;
      return {...next,requestId:result.requestId,physicalOutputVerified:false};
    });
    this.queue=job.catch(()=>{}); return job;
  }
}
