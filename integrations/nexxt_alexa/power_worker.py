"""Bounded Nexxt outlet control via the existing HA/Alexa account session.

Runs inside Home Assistant; no account credentials ever leave the container.
Only owner-mapped individual decorative outlets are supported. No master strip,
raw API request, DMX operation, credential update, or routine is exposed.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from http import HTTPMethod
import json
import logging
from pathlib import Path
import re
import stat
import sys

TARGET_LABELS = {'pulpos': 'Pulpos', 'tachos_negros': 'Tachos Negros',
                 'mini_lasers': 'Mini Lasers', 'fan01': 'Toma TV 01', 'fan02': 'Toma TV 02'}
TARGET_LABEL_ALIASES = {'pulpos': frozenset({'Pulpos', 'Enchufe Pulpos'})}
MAP_PATH = Path('/config/.inneros-private/atlas-nexxt-power-map.json')
STATE_QUERY = '''query NexxtPower($ids:[String]!){
 listEndpoints(listEndpointsInput:{endpointIds:$ids,maxAgeInMillis:0,latencyTolerance:HIGH,includeHouseholdDevices:true}){
  endpoints{id friendlyNameObject{value{text}} manufacturer{value{text}} model{value{text}}
   features{name properties{name __typename
    ... on Power{powerStateValue timeOfSample error{type}}
    ... on Reachability{reachabilityStatusValue timeOfSample error{type}}
   }}
  }
 }
}'''
POWER_MUTATION = '''mutation NexxtPower($input:SetEndpointFeaturesInput!){
 setEndpointFeatures(setEndpointFeaturesInput:$input){
  featureControlResponses{endpointId featureName featureOperationName code}
  errors{endpointId code}
 }
}'''


def selected_targets(request: dict, mapping: dict) -> list[str]:
    if not isinstance(request, dict) or request.get('action') not in ('status', 'power'):
        raise ValueError('explicit_status_or_power_required')
    if request['action'] == 'status':
        if set(request) - {'action', 'target'}:
            raise ValueError('unexpected_fields')
    elif set(request) != {'action', 'target', 'turn_on'} or type(request['turn_on']) is not bool:
        raise ValueError('explicit_boolean_power_required')
    target = request.get('target')
    if target is None and request['action'] == 'status':
        selected = list(mapping)
    elif target == 'holo_fans':
        selected = ['fan01', 'fan02']
    elif target in TARGET_LABELS:
        selected = [target]
    else:
        raise ValueError('unknown_or_protected_power_target')
    if not selected or any(t not in mapping for t in selected):
        raise ValueError('owner_mapping_missing')
    return selected


def validate_mapping(mapping: dict) -> None:
    if not isinstance(mapping, dict) or not mapping or set(mapping) - set(TARGET_LABELS):
        raise ValueError('invalid_owner_mapping')
    ids = []
    for target, row in mapping.items():
        if set(row) != {'endpoint_id', 'name', 'manufacturer', 'model'}:
            raise ValueError('invalid_endpoint_fields')
        if row['name'] not in TARGET_LABEL_ALIASES.get(target, {TARGET_LABELS[target]}) or row['manufacturer'] != 'Nexxt Solutions Home':
            raise ValueError('unapproved_device_identity')
        if row['model'] not in ('NHP-E610', '604S'):
            raise ValueError('unapproved_device_model')
        if not re.fullmatch(r'amzn1\.alexa\.endpoint\.[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', row['endpoint_id']):
            raise ValueError('invalid_endpoint_id')
        ids.append(row['endpoint_id'])
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate_endpoint_mapping')


def fresh(timestamp: str | None, now: datetime) -> bool:
    try:
        age = (now - datetime.fromisoformat(timestamp.replace('Z', '+00:00'))).total_seconds()
        return -30 <= age <= 60
    except (TypeError, ValueError, AttributeError):
        return False


def decode_states(payload: dict, mapping: dict, targets: list[str], now: datetime) -> list[dict]:
    if payload.get('errors'):
        raise RuntimeError('power_query_rejected')
    nodes = {n['id']: n for n in (payload.get('data', {}).get('listEndpoints') or {}).get('endpoints', [])}
    rows = []
    for target in targets:
        spec = mapping[target]
        node = nodes.get(spec['endpoint_id'])
        if node is None:
            raise RuntimeError('mapped_device_not_returned')
        def text(key):
            return ((node.get(key) or {}).get('value') or {}).get('text')
        if any(text(k) != spec[v] for k, v in [('friendlyNameObject', 'name'), ('manufacturer', 'manufacturer'), ('model', 'model')]):
            raise RuntimeError('mapped_device_identity_changed')
        props = {p['__typename']: p for f in node.get('features', []) for p in f.get('properties', [])}
        power, reach = props.get('Power', {}), props.get('Reachability', {})
        state = {'ON': 'on', 'OFF': 'off'}.get(power.get('powerStateValue'), 'unavailable')
        is_fresh = fresh(power.get('timeOfSample'), now) and fresh(reach.get('timeOfSample'), now)
        available = is_fresh and state in ('on', 'off') and reach.get('reachabilityStatusValue') == 'OK' and not power.get('error') and not reach.get('error')
        rows.append({'target': target, 'endpoint_id': spec['endpoint_id'], 'name': spec['name'],
                     'state': state if available else 'unavailable', 'reported_state': state,
                     'sample_at': power.get('timeOfSample'), 'fresh': is_fresh,
                     'available': available, 'provider': 'nexxt_via_alexa'})
    return rows


async def execute(request: dict, mapping: dict, rpc, now_fn=lambda: datetime.now(timezone.utc)) -> dict:
    validate_mapping(mapping)
    targets = selected_targets(request, mapping)
    ids = [mapping[t]['endpoint_id'] for t in targets]
    before = decode_states(await rpc(STATE_QUERY, {'ids': ids}), mapping, targets, now_fn())
    base = {'target': request.get('target'), 'provider': 'nexxt_via_alexa',
            'control_plane': 'mains_power', 'physical_light_verified': False, 'dmx_changed': False}
    if request['action'] == 'status':
        return {**base, 'ok': True, 'entities': before,
                'verified': all(r['available'] and r['state'] == 'on' for r in before)}
    if not all(r['available'] for r in before):
        return {**base, 'ok': False, 'verified': False, 'entities': before,
                'reason': 'fresh outlet state unavailable; no power command sent', 'command_sent': False}
    wanted = 'on' if request['turn_on'] else 'off'
    pending = [r for r in before if r['state'] != wanted]
    if pending:
        operation = 'turnOn' if request['turn_on'] else 'turnOff'
        # A single write, never retried. Outer typed API supplies durable idempotency.
        response = await rpc(POWER_MUTATION, {'input': {'featureControlRequests': [
            {'endpointId': r['endpoint_id'], 'featureName': 'power',
             'featureOperationName': operation, 'payload': {}} for r in pending]}})
        detail = (response.get('data') or {}).get('setEndpointFeatures') or {}
        if response.get('errors') or detail.get('errors'):
            return {**base, 'ok': False, 'verified': False, 'command_sent': True,
                    'reason': 'provider rejected power command; not retried', 'entities': before}
        responses = detail.get('featureControlResponses') or []
        accepted = {r.get('endpointId') for r in responses if r.get('featureName') == 'power'
                    and r.get('featureOperationName') == operation and str(r.get('code')).upper() in {'SUCCESS', 'SUCCESSFUL', '200', 'OK'}}
        if accepted != {r['endpoint_id'] for r in pending}:
            return {**base, 'ok': False, 'verified': False, 'command_sent': True,
                    'reason': 'provider did not confirm the exact power request; not retried', 'entities': before}
        # Always read back from the provider; HTTP 200/mutation acceptance is not proof.
        after = decode_states(await rpc(STATE_QUERY, {'ids': ids}), mapping, targets, now_fn())
        if not all(r['available'] and r['state'] == wanted for r in after):
            await asyncio.sleep(0.35)
            after = decode_states(await rpc(STATE_QUERY, {'ids': ids}), mapping, targets, now_fn())
    else:
        after = before
    rows = [{**a, 'before': b['state'], 'after': a['state'],
             'changed': b['state'] != a['state'], 'verified': a['available'] and a['state'] == wanted}
            for b, a in zip(before, after)]
    verified = all(r['verified'] for r in rows)
    return {**base, 'ok': verified, 'verified': verified, 'state': wanted if verified else 'unavailable',
            'entities': rows, 'command_sent': bool(pending),
            'reason': 'switch state verified with fresh Nexxt sample' if verified else 'power command sent; fresh confirmation unavailable'}


async def main():
    from aiohttp import ClientSession, ClientTimeout
    from aioamazondevices.api import AmazonEchoApi
    logging.getLogger('aioamazondevices').setLevel(logging.CRITICAL)
    request = json.loads(sys.stdin.read(2048))
    info = MAP_PATH.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
        raise ValueError('unsafe_owner_mapping_permissions')
    mapping = json.loads(MAP_PATH.read_text())
    validate_mapping(mapping)
    selected_targets(request, mapping)  # reject requests before any account access
    config = json.loads(Path('/config/.storage/core.config_entries').read_text())
    entries = [e['data'] for e in config['data']['entries'] if e['domain'] == 'alexa_devices']
    if len(entries) != 1 or not entries[0].get('login_data'):
        raise RuntimeError('existing_alexa_session_unavailable')
    entry = entries[0]
    async with ClientSession(timeout=ClientTimeout(total=6)) as client:
        api = AmazonEchoApi(client, entry['username'], entry['password'], entry['login_data'])
        async def rpc(query, variables):
            _, response = await api._http_wrapper.session_request(method=HTTPMethod.POST,
                url=f'https://alexa.amazon.{api._session_state_data.domain}/nexus/v1/graphql',
                input_data={'query': query, 'variables': variables}, json_data=True)
            return await api._http_wrapper.response_to_json(response)
        print(json.dumps(await execute(request, mapping, rpc)))


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as exc:
        # Neither credential values nor provider exception messages are returned.
        print(json.dumps({'ok': False, 'verified': False, 'error_type': type(exc).__name__,
                          'reason': 'Nexxt power session or request unavailable; no automatic retry',
                          'dmx_changed': False, 'physical_light_verified': False}))
