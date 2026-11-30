import importlib.util
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dmx_language", ROOT / "scripts/normalize_alexa_dmx_language.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

@pytest.mark.parametrize("locale", ["en-US", "es-US", "es-ES", "es-MX"])
def test_bilingual_dmx_keeps_other_intents_and_invocation_unchanged(locale):
    source = json.loads((ROOT / f"docs/alexa-custom-skill-{locale}.json").read_text())
    normalized = module.normalize_model(source)
    assert module.normalize_model(normalized) == normalized
    before = source["interactionModel"]["languageModel"]
    after = normalized["interactionModel"]["languageModel"]
    assert after["invocationName"] == before["invocationName"] == "atlas control"
    assert [x for x in after["intents"] if x["name"] != "DMXColorIntent"] == [
        x for x in before["intents"] if x["name"] != "DMXColorIntent"]
    samples = next(x for x in after["intents"] if x["name"] == "DMXColorIntent")["samples"]
    assert "pon {fixtureTarget} en {dmxColor}" in samples
    assert "set {fixtureTarget} to {dmxColor}" in samples
    targets = next(x for x in after["types"] if x["name"] == "FIXTURE_TARGET")["values"]
    for alias, canonical in [("spider", "spiders"), ("pulpo", "pulpos")]:
        matches = [x["name"]["value"] for x in targets
                   if alias in [x["name"]["value"], *x["name"].get("synonyms", [])]]
        assert matches == [canonical]

def test_normalization_preserves_unrelated_model_data():
    source = json.loads((ROOT / "docs/alexa-custom-skill-en-US.json").read_text())
    source["interactionModel"]["languageModel"]["customIntactMarker"] = "preserve"
    source["interactionModel"]["unexpectedFutureFeature"] = {"preserve": True}
    result = module.normalize_model(source)
    assert result["interactionModel"]["unexpectedFutureFeature"] == {"preserve": True}
    assert result["interactionModel"]["languageModel"]["customIntactMarker"] == "preserve"
