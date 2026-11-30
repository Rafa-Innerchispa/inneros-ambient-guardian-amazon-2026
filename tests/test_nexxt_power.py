import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

from ambient_guardian.nexxt_power import NexxtPowerBridge
from ambient_guardian.home_assistant import HomeAssistantBridge
from ambient_guardian.lighting_api import lighting_status, lighting_command

WORKER = Path(__file__).resolve().parents[1] / 'integrations/nexxt_alexa/power_worker.py'
spec = importlib.util.spec_from_file_location('nexxt_power_worker_test', WORKER)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)
NOW = datetime(2026, 11, 29, 16, 0, tzinfo=timezone.utc)
MAPPING = {'pulpos': {'endpoint_id': 'amzn1.alexa.endpoint.00000000-0000-0000-0000-000000000001',
                      'name': 'Pulpos', 'manufacturer': 'Nexxt Solutions Home', 'model': 'NHP-E610'}}

def response(state='OFF', age=0, reachable='OK', identity='Pulpos'):
    sample = (NOW - timedelta(seconds=age)).isoformat()
    return {'data': {'listEndpoints': {'endpoints': [{
        'id': MAPPING['pulpos']['endpoint_id'],
        'friendlyNameObject': {'value': {'text': identity}},
        'manufacturer': {'value': {'text': 'Nexxt Solutions Home'}},
        'model': {'value': {'text': 'NHP-E610'}},
        'features': [{'properties': [
            {'__typename': 'Power', 'powerStateValue': state, 'timeOfSample': sample, 'error': None},
            {'__typename': 'Reachability', 'reachabilityStatusValue': reachable, 'timeOfSample': sample, 'error': None}]}]}]}}}

def accepted(operation='turnOn'):
    return {'data': {'setEndpointFeatures': {'featureControlResponses': [{
        'endpointId': MAPPING['pulpos']['endpoint_id'], 'featureName': 'power',
        'featureOperationName': operation, 'code': 'SUCCESS'}], 'errors': []}}}

class RPC:
    def __init__(self, replies): self.replies, self.calls = iter(replies), []
    async def __call__(self, query, variables):
        self.calls.append((query, variables))
        return next(self.replies)

def execute(request, replies):
    rpc = RPC(replies)
    result = asyncio.run(worker.execute(request, MAPPING, rpc, now_fn=lambda: NOW))
    return result, rpc.calls

def test_fresh_off_is_available_without_claiming_on_or_sending_a_command():
    result, calls = execute({'action': 'status', 'target': 'pulpos'}, [response()])
    assert result['ok'] and not result['verified']
    assert result['entities'][0]['available'] and result['entities'][0]['state'] == 'off'
    assert len(calls) == 1 and 'mutation ' not in calls[0][0]
    assert 'maxAgeInMillis:0' in calls[0][0] and 'latencyTolerance:HIGH' in calls[0][0]

def test_power_on_requires_exact_endpoint_ack_and_fresh_readback():
    result, calls = execute({'action': 'power', 'target': 'pulpos', 'turn_on': True},
                            [response(), accepted(), response('ON')])
    assert result['ok'] and result['verified'] and result['state'] == 'on'
    assert result['dmx_changed'] is False and not result['physical_light_verified']
    writes = [c for c in calls if 'mutation ' in c[0]]
    assert len(writes) == 1
    assert writes[0][1]['input']['featureControlRequests'] == [{
        'endpointId': MAPPING['pulpos']['endpoint_id'], 'featureName': 'power',
        'featureOperationName': 'turnOn', 'payload': {}}]

def test_power_off_never_controls_any_other_endpoint():
    result, calls = execute({'action': 'power', 'target': 'pulpos', 'turn_on': False},
                            [response('ON'), accepted('turnOff'), response('OFF')])
    assert result['verified'] and result['state'] == 'off'
    assert calls[1][1]['input']['featureControlRequests'][0]['featureOperationName'] == 'turnOff'

def test_already_desired_power_is_a_fresh_verified_noop():
    result, calls = execute({'action': 'power', 'target': 'pulpos', 'turn_on': True}, [response('ON')])
    assert result['verified'] and not result['command_sent'] and len(calls) == 1

@pytest.mark.parametrize('bad', [{}, {'action':'dmx','target':'pulpos'},
    {'action':'power','target':'Regleta Luces','turn_on':True},
    {'action':'power','target':'server','turn_on':False},
    {'action':'power','target':'pulpos','turn_on':'yes'},
    {'action':'power','target':'pulpos','turn_on':True,'endpointId':'other'}])
def test_unsafe_or_ambiguous_requests_fail_before_any_account_request(bad):
    rpc = RPC([])
    with pytest.raises(ValueError): asyncio.run(worker.execute(bad, MAPPING, rpc))
    assert rpc.calls == []

@pytest.mark.parametrize('kwargs', [{'age':86400}, {'reachable':'UNREACHABLE'}, {'state':'UNKNOWN'}])
def test_stale_or_unreachable_state_cannot_authorize_a_write(kwargs):
    result, calls = execute({'action':'power','target':'pulpos','turn_on':True}, [response(**kwargs)])
    assert not result['ok'] and not result['command_sent'] and len(calls) == 1

def test_identity_change_never_falls_back_to_master_or_fuzzy_name():
    rpc = RPC([response(identity='Regleta Luces')])
    with pytest.raises(RuntimeError, match='identity_changed'):
        asyncio.run(worker.execute({'action':'power','target':'pulpos','turn_on':True},MAPPING,rpc,now_fn=lambda:NOW))
    assert len(rpc.calls) == 1

def test_rejected_write_is_not_retried():
    result, calls = execute({'action':'power','target':'pulpos','turn_on':True},
                            [response(), {'data':{'setEndpointFeatures':{'errors':[{'code':'FAILED'}]}}}])
    assert not result['ok'] and result['command_sent'] and len(calls) == 2

def test_http_success_without_exact_ack_is_not_verified():
    result, calls = execute({'action':'power','target':'pulpos','turn_on':True}, [response(), {'data':{}}])
    assert not result['verified'] and len(calls) == 2

def test_delayed_confirmation_retries_reads_only():
    result, calls = execute({'action':'power','target':'pulpos','turn_on':True},
                            [response(), accepted(), response(), response('ON')])
    assert result['verified'] and len([c for c in calls if 'mutation ' in c[0]]) == 1

def test_duplicate_endpoint_mapping_is_rejected():
    mapping = deepcopy(MAPPING)
    mapping['tachos_negros'] = {**mapping['pulpos'], 'name': 'Tachos Negros'}
    with pytest.raises(ValueError, match='duplicate'): worker.validate_mapping(mapping)

def test_group_requires_both_explicit_fan_mappings():
    with pytest.raises(ValueError, match='mapping_missing'):
        worker.selected_targets({'action':'power','target':'holo_fans','turn_on':True},MAPPING)

@pytest.fixture
def bridge(tmp_path):
    source = tmp_path/'power_worker.py'; source.write_text('# SHA verified source\n');source.chmod(0o600)
    manifest = tmp_path/'nexxt-power.json'
    manifest.write_text(json.dumps({'schema_version':1,'worker_source':str(source),
        'worker_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'targets':['pulpos']}))
    manifest.chmod(0o600)
    run = Mock(return_value=SimpleNamespace(returncode=0,stdout=json.dumps({'ok':True,'verified':True,'entities':[]})))
    return NexxtPowerBridge(manifest,run=run), source, manifest, run

def test_host_worker_executes_only_fixed_verified_source_and_json_stdin(bridge):
    provider, source, _, run = bridge
    assert provider.control('pulpos',turn_on=True)['verified']
    argv = run.call_args.args[0]
    assert argv == ['docker','exec','-i','homeassistant','python','-c',source.read_text()]
    assert json.loads(run.call_args.kwargs['input']) == {'action':'power','target':'pulpos','turn_on':True}
    assert 'shell' not in run.call_args.kwargs

def test_tampered_worker_fails_closed_before_process_launch(bridge):
    provider, source, _, run = bridge
    source.write_text('# changed')
    assert not provider.control('pulpos',turn_on=True)['ok']; run.assert_not_called()

def test_unmapped_target_cannot_run_worker(bridge):
    provider, _, _, run = bridge
    assert not provider.control('server',turn_on=False)['ok'];run.assert_not_called()

def test_home_bridge_delegates_power_but_inspection_never_powers_it(monkeypatch):
    home = HomeAssistantBridge()
    provider = Mock(); provider.handles.return_value=True
    provider.inspect.return_value={'ok':True,'entities':[]}
    provider.control.return_value={'ok':True,'verified':True,'dmx_changed':False}
    home._nexxt_power=provider
    assert home.inspect_fixture_power('pulpos')['ok'];provider.control.assert_not_called()
    assert home.control_fixture_power('pulpos',turn_on=True)['verified']
    provider.control.assert_called_once_with('pulpos',turn_on=True)

def test_catalog_keeps_external_endpoints_separate_from_ha_entity_ids():
    home=SimpleNamespace(dmx_power_map={},external_fixture_power_status=lambda:{'configured_targets':['pulpos'],
        'entities':[{'target':'pulpos','endpoint_id':'owner-endpoint','state':'off','available':True,'fresh':True,'sample_at':NOW.isoformat()}]})
    state=SimpleNamespace(home_assistant=home,dmx=SimpleNamespace(status=lambda:SimpleNamespace(as_dict=lambda:{'target_allowlist':['pulpos']})))
    result=lighting_status(state)
    assert result['fixtures']['pulpos']['power_available']
    assert result['fixtures']['pulpos']['power_entities']==[]
    assert result['fixtures']['pulpos']['power_state']=='off'
    assert result['power']['groups']=={} and not result['implicit_power_on']

def test_public_dmx_never_calls_nexxt_power(tmp_path,monkeypatch):
    monkeypatch.setenv('ATLAS_LIGHTING_ACTION_DB',str(tmp_path/'actions.sqlite3'))
    power=Mock()
    state=SimpleNamespace(home_assistant=SimpleNamespace(control_fixture_power=power),
        dmx=SimpleNamespace(apply_color=lambda *a,**k:{'engine_accepted':True}))
    result=lighting_command(state,'dmx',{'target':'pulpos','color':'verde','brightness':64,'request_id':'dmx-power-separation-test'})
    assert result['power_switches_changed'] is False; power.assert_not_called()


def test_explicit_owner_outlet_rename_preserves_exact_identity_validation():
    mapping = deepcopy(MAPPING)
    mapping['pulpos']['name'] = 'Enchufe Pulpos'
    worker.validate_mapping(mapping)
    rows = worker.decode_states(response('ON', identity='Enchufe Pulpos'), mapping, ['pulpos'], NOW)
    assert rows[0]['available'] and rows[0]['state'] == 'on'
    with pytest.raises(RuntimeError, match='identity'):
        worker.decode_states(response('ON', identity='Pulpos'), mapping, ['pulpos'], NOW)
    mapping['pulpos']['name'] = 'Unapproved outlet'
    with pytest.raises(ValueError, match='identity'):
        worker.validate_mapping(mapping)
