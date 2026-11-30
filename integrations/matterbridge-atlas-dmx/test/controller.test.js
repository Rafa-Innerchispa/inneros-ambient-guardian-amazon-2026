import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {AtlasDmxClient,PulposController,API,DEFAULT_STATE} from '../controller.js';

function fake(){
  const calls=[];return {calls,apply:async(rgb,brightness)=>{
    calls.push({rgb,brightness});return {requestId:'test',physicalOutputVerified:false};
  }};
}
test('color command controls only DMX Pulpos; client has no power API',async()=>{
  const calls=[];
  const client=new AtlasDmxClient('test-token',async(url,options)=>{
    calls.push({url,options});return {ok:true,json:async()=>({ok:true,engine_accepted:true,power_switches_changed:false,target:'pulpos'})};
  });
  const c=new PulposController(client);
  await c.command('moveToHueAndSaturation',{hue:169,saturation:254});
  assert.equal(calls.length,1);assert.equal(calls[0].url,API+'dmx');
  const payload=JSON.parse(calls[0].options.body);
  assert.equal(payload.target,'pulpos');assert.equal(payload.brightness,64);
  assert.equal(payload.color.slice(5),'ff');assert.equal('turn_on' in payload,false);
  assert.equal(c.state.on,true);
});
test('off sends black DMX, and on restores color without outlet changes',async()=>{
  const client=fake(),c=new PulposController(client);
  await c.command('moveToHueAndSaturation',{hue:0,saturation:254});
  await c.command('off');await c.command('on');
  assert.deepEqual(client.calls,[{rgb:'#ff0000',brightness:64},{rgb:'#000000',brightness:1},{rgb:'#ff0000',brightness:64}]);
});
test('brightness zero and restore are logical DMX dimming',async()=>{
  const client=fake(),c=new PulposController(client);
  await c.command('moveToLevelWithOnOff',{level:100});
  await c.command('moveToLevelWithOnOff',{level:0});
  await c.command('on');assert.equal(c.state.level,100);
  assert.equal(client.calls[1].rgb,'#000000');assert.equal(client.calls[2].brightness,100);
});
test('unsupported operations and invalid values never call Atlas',async()=>{
  const client=fake(),c=new PulposController(client);
  await assert.rejects(c.command('restart'));
  await assert.rejects(c.command('moveToLevel',{level:255}));
  await assert.rejects(c.command('moveToHueAndSaturation',{hue:-1,saturation:254}));
  assert.equal(client.calls.length,0);
});
test('failed and uncertain writes are not retried or recorded as success',async()=>{
  let calls=0;
  const c=new PulposController({apply:async()=>{calls++;throw new Error('timeout');}});
  await assert.rejects(c.command('on'));
  assert.equal(calls,1);assert.deepEqual(c.state,DEFAULT_STATE);
});
test('API success must explicitly confirm unchanged power and exact target',async()=>{
  for(const result of [{ok:true},{ok:true,engine_accepted:true,power_switches_changed:true,target:'pulpos'},
      {ok:true,engine_accepted:true,power_switches_changed:false,target:'todas'}]){
    const client=new AtlasDmxClient('test-token',async()=>({ok:true,json:async()=>result}));
    await assert.rejects(client.apply('#0000ff',64));
  }
});
test('sequential partial color changes preserve preceding saturation changes',async()=>{
  const client=fake(),c=new PulposController(client);
  await Promise.all([c.command('moveToSaturation',{saturation:254}),c.command('moveToHue',{hue:169})]);
  assert.equal(c.state.saturation,254);assert.equal(c.state.rgb.slice(5),'ff');
});
test('restart loads logical state but never replays a physical command',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'atlas-matter-test-')),path=join(dir,'state.json');
  const first=new PulposController(fake(),path);await first.command('on');
  const client=fake(),second=new PulposController(client,path);await second.load();
  assert.equal(second.state.on,true);assert.equal(client.calls.length,0);
  assert.equal((await readFile(path,'utf8')).includes('test-token'),false);
});

test('availability requires fresh outlet ON and a live DMX engine',async()=>{
  const result={dmx:{engine:{reachable:true}},fixtures:{pulpos:{power_state:'on',power_state_fresh:true}}};
  const client=new AtlasDmxClient('test-token',async()=>({ok:true,json:async()=>result}));
  assert.equal(await client.reachable(),true);
  result.fixtures.pulpos.power_state_fresh=false;
  assert.equal(await client.reachable(),false);
  result.fixtures.pulpos.power_state_fresh=true;result.fixtures.pulpos.power_state='off';
  assert.equal(await client.reachable(),false);
  result.fixtures.pulpos.power_state='on';result.dmx.engine.reachable=false;
  assert.equal(await client.reachable(),false);
});
