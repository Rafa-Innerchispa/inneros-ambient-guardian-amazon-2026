"""Preserve an existing Alexa model while normalizing bilingual DMX commands."""
from __future__ import annotations
from copy import deepcopy
import json
from pathlib import Path
import sys

DMX_SAMPLES = (
    "change {fixtureTarget} to {dmxColor}",
    "set {fixtureTarget} to {dmxColor}",
    "set the {fixtureTarget} to {dmxColor}",
    "pon {fixtureTarget} en {dmxColor}",
    "pon los {fixtureTarget} en {dmxColor}",
    "cambia {fixtureTarget} a {dmxColor}",
    "cambia los {fixtureTarget} a {dmxColor}",
    "cambie {fixtureTarget} a {dmxColor}",
    "ponga {fixtureTarget} en {dmxColor}",
)
COLOR_PAIRS = (("red", "rojo"), ("green", "verde"), ("blue", "azul"),
    ("orange", "naranja"), ("purple", "morado"), ("yellow", "amarillo"),
    ("pink", "rosa"), ("cyan", "cian"), ("white", "blanco"))

def normalize_model(document: dict) -> dict:
    result = deepcopy(document)
    language = result["interactionModel"]["languageModel"]
    intent = next(x for x in language["intents"] if x["name"] == "DMXColorIntent")
    intent["samples"] = list(dict.fromkeys([*intent["samples"], *DMX_SAMPLES]))
    targets = next(x for x in language["types"] if x["name"] == "FIXTURE_TARGET")["values"]
    by_name = {x["name"]["value"].lower(): x["name"] for x in targets}
    all_aliases = {n.lower() for x in targets for n in [x["name"]["value"], *x["name"].get("synonyms", [])]}
    for canonical, aliases in (("pulpos", ("pulpo", "luces pulpos", "efectos pulpos")),
                               ("spiders", ("spider", "spider lights"))):
        target = by_name[canonical]
        for alias in aliases:
            if alias not in all_aliases:
                target.setdefault("synonyms", []).append(alias)
                all_aliases.add(alias)
    colors = next(x for x in language["types"] if x["name"] == "DMX_COLOR")["values"]
    color_names = {x["name"]["value"].lower(): x["name"] for x in colors}
    color_aliases = {n.lower() for x in colors for n in [x["name"]["value"], *x["name"].get("synonyms", [])]}
    for english, spanish in COLOR_PAIRS:
        target = color_names.get(english) or color_names.get(spanish)
        if target is None:
            continue
        for alias in (english, spanish):
            if alias not in color_aliases:
                target.setdefault("synonyms", []).append(alias)
                color_aliases.add(alias)
    return result

if __name__ == "__main__":
    source, destination = map(Path, sys.argv[1:3])
    model = normalize_model(json.loads(source.read_text()))
    destination.write_text(json.dumps(model, indent=2, ensure_ascii=False) + "\n")
