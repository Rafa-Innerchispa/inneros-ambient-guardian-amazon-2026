import {test} from 'node:test';
import assert from 'node:assert/strict';
import {hsvToHex,hexToHsv,xyToHex,miredToHex} from '../color.js';

test('Matter hue/saturation covers red, green, blue and white',()=>{
  assert.equal(hsvToHex(0,254),'#ff0000');
  assert.equal(hsvToHex(254,254),'#ff0000');
  assert.equal(hsvToHex(0,0),'#ffffff');
  const green=hsvToHex(85,254),blue=hsvToHex(169,254);
  assert.equal(green.slice(3,5),'ff');assert.equal(green.slice(1,3),'00');
  assert.equal(blue.slice(5,7),'ff');assert.equal(blue.slice(1,3),'00');
});
test('CIE xy blue and green become RGB colors rather than brightness',()=>{
  assert.equal(xyToHex(Math.round(.1355*65536),Math.round(.0399*65536)),'#0000ff');
  const green=xyToHex(Math.round(.1724*65536),Math.round(.7468*65536));
  assert.equal(green.slice(3,5),'ff');
});
test('Kelvin conversion is bounded and returns RGB',()=>{
  assert.match(miredToHex(147),/^#[0-9a-f]{6}$/);
  assert.match(miredToHex(500),/^#[0-9a-f]{6}$/);
});
test('invalid color requests fail before reaching any device',()=>{
  for(const bad of [-1,255,NaN,'85']) assert.throws(()=>hsvToHex(bad,254));
  assert.throws(()=>xyToHex(100,0));assert.throws(()=>xyToHex(60000,60000));
  assert.throws(()=>miredToHex(0));assert.throws(()=>hexToHsv('red'));
});
