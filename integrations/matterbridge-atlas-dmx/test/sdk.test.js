import {test} from 'node:test';
import assert from 'node:assert/strict';
import {ColorControl,OnOff,LevelControl} from 'matterbridge/matter/clusters';
import {PulposController} from '../controller.js';
import {buildPulposEndpoint} from '../module.js';

test('real SDK exposes RGB light capabilities and dispatches a native color command',async()=>{
  const calls=[];
  const controller=new PulposController({apply:async(rgb,brightness)=>{
    calls.push({rgb,brightness});return {requestId:'sdk-test'};
  }});
  const device=buildPulposEndpoint(controller);
  assert.equal(device.deviceName,'Pulpos');
  assert.equal(device.hasClusterServer(ColorControl.id),true);
  assert.equal(device.hasClusterServer(OnOff.id),true);
  assert.equal(device.hasClusterServer(LevelControl.id),true);
  await device.executeCommandHandler('moveToHueAndSaturation',{hue:169,saturation:254},'ColorControl',{},device);
  assert.equal(calls.length,1);assert.equal(calls[0].rgb.slice(5),'ff');
  await device.executeCommandHandler('off',{},'OnOff',{},device);
  assert.deepEqual(calls[1],{rgb:'#000000',brightness:1});
});

test('SDK propagates rejected DMX writes instead of acknowledging success',async()=>{
  const controller=new PulposController({apply:async()=>{throw new Error('provider unavailable');}});
  const device=buildPulposEndpoint(controller);
  await assert.rejects(device.executeCommandHandler('moveToColor',{colorX:8880,colorY:2615},'ColorControl',{},device),/provider unavailable/);
  assert.equal(controller.state.on,false);
});
