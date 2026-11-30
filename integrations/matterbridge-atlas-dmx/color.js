export function integer(value, min, max, label) {
  if (!Number.isInteger(value) || value < min || value > max) throw new RangeError(`Invalid ${label}`);
  return value;
}

function byte(value) { return Math.round(Math.max(0, Math.min(255, value))); }
export function hex(rgb) { return '#' + rgb.map(v => byte(v).toString(16).padStart(2, '0')).join(''); }

export function hsvToHex(hue, saturation) {
  integer(hue, 0, 254, 'hue'); integer(saturation, 0, 254, 'saturation');
  const h = (hue / 254 * 6) % 6, s = saturation / 254;
  const x = s * (1 - Math.abs(h % 2 - 1)), m = 1 - s;
  const sectors = [[s,x,0],[x,s,0],[0,s,x],[0,x,s],[x,0,s],[s,0,x]];
  return hex(sectors[Math.floor(h)].map(v => (v + m) * 255));
}

export function hexToHsv(rgb) {
  if (!/^#[0-9a-f]{6}$/i.test(rgb)) throw new RangeError('Invalid RGB color');
  const [r,g,b] = [1,3,5].map(i => parseInt(rgb.slice(i, i+2), 16) / 255);
  const max = Math.max(r,g,b), min = Math.min(r,g,b), delta = max-min;
  let h = delta === 0 ? 0 : max === r ? ((g-b)/delta + 6) % 6 : max === g ? (b-r)/delta + 2 : (r-g)/delta + 4;
  return { hue: Math.round(h/6*254), saturation: max === 0 ? 0 : Math.round(delta/max*254) };
}

export function xyToHex(colorX, colorY) {
  integer(colorX, 0, 65279, 'colorX'); integer(colorY, 1, 65279, 'colorY');
  const x=colorX/65536, y=colorY/65536;
  if (x+y > 1) throw new RangeError('Invalid xy color');
  const X=x/y, Z=(1-x-y)/y;
  let rgb=[3.2406*X-1.5372-0.4986*Z, -0.9689*X+1.8758+0.0415*Z, 0.0557*X-0.2040+1.057*Z].map(v=>Math.max(0,v));
  const max=Math.max(1,...rgb); rgb=rgb.map(v=>v/max);
  return hex(rgb.map(v=>(v<=0.0031308 ? 12.92*v : 1.055*Math.pow(v,1/2.4)-0.055)*255));
}

export function miredToHex(mireds) {
  integer(mireds, 147, 500, 'color temperature');
  const t=1000000/mireds/100;
  const r=t<=66 ? 255 : 329.698727446*Math.pow(t-60,-0.1332047592);
  const g=t<=66 ? 99.4708025861*Math.log(t)-161.1195681661 : 288.1221695283*Math.pow(t-60,-0.0755148492);
  const b=t>=66 ? 255 : t<=19 ? 0 : 138.5177312231*Math.log(t-10)-305.0447927307;
  return hex([r,g,b]);
}
