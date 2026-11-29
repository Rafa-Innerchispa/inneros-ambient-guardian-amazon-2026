import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('locale', ['en-US', 'es-US', 'es-MX', 'es-ES'])
def test_power_sphere_aliases_resolve_to_the_exact_switch_target(locale):
    model = json.loads((ROOT / ('docs/alexa-custom-skill-' + locale + '.json')).read_text())
    lm = model['interactionModel']['languageModel']
    targets = next(t for t in lm['types'] if t['name'] == 'FIXTURE_TARGET')
    for canonical, alias in [('esfera disco', 'disco sphere'), ('esfera led', 'led sphere')]:
        name = next(v['name'] for v in targets['values'] if v['name']['value'] == canonical)
        assert alias in name.get('synonyms', [])
        assert sum(alias == v['name']['value'] or alias in v['name'].get('synonyms', []) for v in targets['values']) == 1

def test_english_power_accepts_articles_without_swallowing_the_device_name():
    model = json.loads((ROOT / 'docs/alexa-custom-skill-en-US.json').read_text())
    intents = {i['name']: i for i in model['interactionModel']['languageModel']['intents']}
    assert 'turn off the {fixtureTarget}' in intents['FixturePowerOffIntent']['samples']
    assert 'turn on the {fixtureTarget}' in intents['FixturePowerOnIntent']['samples']
