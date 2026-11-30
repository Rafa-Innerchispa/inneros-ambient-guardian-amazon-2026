"""An installer must preserve the current owner map, never revive stale labels."""
import importlib.util
from copy import deepcopy
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location('install_nexxt_test', Path(__file__).resolve().parents[1]/'scripts/install_nexxt_power_bridge.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

ROW = {'endpoint_id':'amzn1.alexa.endpoint.00000000-0000-0000-0000-000000000001',
       'name':'Enchufe Pulpos','manufacturer':'Nexxt Solutions Home','model':'NHP-E610'}

def test_existing_renamed_map_wins_over_old_inventory_without_changing_endpoint():
    current={'pulpos':deepcopy(ROW)}
    stale=[{**ROW,'name':'Pulpos','endpoint_id':'amzn1.alexa.endpoint.00000000-0000-0000-0000-000000000002'}]
    assert installer.prepare_owner_mapping(stale,current)==current
    assert current['pulpos']['endpoint_id']==ROW['endpoint_id']

@pytest.mark.parametrize('field,value', [('name','Some other outlet'),('model','Router'),
                                       ('manufacturer','Other'),('endpoint_id','http://other')])
def test_invalid_current_map_fails_instead_of_recovering_from_inventory(field,value):
    current={'pulpos':{**ROW,field:value}}
    with pytest.raises(ValueError):installer.prepare_owner_mapping([ROW],current)

def test_duplicate_endpoint_cannot_redirect_a_second_target():
    current={'pulpos':ROW,'tachos_negros':{**ROW,'name':'Tachos Negros'}}
    with pytest.raises(ValueError):installer.prepare_owner_mapping([],current)
