import { MatterbridgeDynamicPlatform, MatterbridgeEndpoint, extendedColorLight, bridgedNode, powerSource } from 'matterbridge';
import { OnOff, LevelControl, ColorControl, BridgedDeviceBasicInformation } from 'matterbridge/matter/clusters';
import { AtlasDmxClient, PulposController, readBridgeToken } from './controller.js';

export function buildPulposEndpoint(controller, onApplied=async()=>{}) {
  const endpoint=new MatterbridgeEndpoint([extendedColorLight,bridgedNode,powerSource], {id:'inneros-pulpos-dmx-v1'},false)
    .createDefaultIdentifyClusterServer()
    .createDefaultBridgedDeviceBasicInformationClusterServer('Pulpos','INNEROS-DMX-PULPOS-01',0xfff1,'InnerChispa','Pulpos DMX RGB')
    .createDefaultOnOffClusterServer(controller.state.on)
    .createDefaultLevelControlClusterServer(controller.state.level)
    .createDefaultColorControlClusterServer(0,0,controller.state.hue,controller.state.saturation)
    .createDefaultPowerSourceWiredClusterServer()
    .addRequiredClusterServers();
  endpoint.addCommandHandler('identify',()=>{});
  for (const command of ['on','off','toggle','moveToLevel','moveToLevelWithOnOff',
      'moveToHueAndSaturation','moveToHue','moveToSaturation','moveToColor','moveToColorTemperature']) {
    endpoint.addCommandHandler(command,async({request})=>{
      const result=await controller.command(command,request);
      await onApplied(result);
    });
  }
  return endpoint;
}

export default function initializePlugin(matterbridge,log,config) { return new AtlasPulposPlatform(matterbridge,log,config); }
export class AtlasPulposPlatform extends MatterbridgeDynamicPlatform {
  constructor(matterbridge,log,config) { super(matterbridge,log,config); this.version='0.1.0'; }
  async onStart() {
    await this.ready;
    this.client=new AtlasDmxClient(await readBridgeToken());
    this.controller=new PulposController(this.client,'/home/node/.matterbridge/atlas-dmx/pulpos-state.json');
    await this.controller.load();
    this.light=buildPulposEndpoint(this.controller,async state=>{
      await this.syncState(state);
      this.log.info('Pulpos DMX command accepted; no outlet command sent.');
    });
    await this.registerDevice(this.light);
    this.log.info('Native Matter RGB endpoint Pulpos registered. Physical power remains separate.');
  }
  async syncState(state=this.controller.state) {
    if(!this.light) return;
    await this.light.setAttribute(OnOff.id,'onOff',state.on,this.log);
    await this.light.setAttribute(LevelControl.id,'currentLevel',state.level,this.log);
    await this.light.setAttribute(ColorControl.id,'currentHue',state.hue,this.log);
    await this.light.setAttribute(ColorControl.id,'currentSaturation',state.saturation,this.log);
  }
  async onConfigure() {
    await super.onConfigure();
    await this.light.setAttribute(ColorControl.id,'options',{executeIfOff:true},this.log);
    await this.syncState();
    const health=async()=>{
      try {await this.light.setAttribute(BridgedDeviceBasicInformation.id,'reachable',await this.client.reachable(),this.log);}
      catch {await this.light.setAttribute(BridgedDeviceBasicInformation.id,'reachable',false,this.log);}
    };
    await health(); this.healthTimer=setInterval(health,30000); this.healthTimer.unref();
  }
  async onShutdown(reason) {
    clearInterval(this.healthTimer);
    await this.controller?.queue;
    await super.onShutdown(reason);
  }
}
