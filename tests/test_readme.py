"""The examples in the README must work as they are."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from homeassistant.setup import async_setup_component

from custom_components.iqhome.const import DOMAIN

from .test_runtime import entry, world  # noqa: F401

README = (Path(__file__).parent.parent / "README.md").read_text("utf-8")
EXAMPLES = [yaml.safe_load(text) for text in re.findall(r"```yaml\n(.*?)```", README, re.DOTALL)]


async def test_the_examples_run(world, entry, tmp_path):  # noqa: F811
    messages = []
    world.config.config_dir = str(tmp_path)  # automation writes its blueprints there

    async def notify(call):
        messages.append(call.data["message"])

    world.services.async_register("notify", "notify", notify)
    world.states.async_set("binary_sensor.fenster_kueche", "on")
    for name in ("gute_nacht", "besuch"):
        world.states.async_set(f"input_button.{name}", "unknown")
    assert len(EXAMPLES) == 3
    assert await async_setup_component(world, "automation", {"automation": EXAMPLES})
    await world.async_block_till_done()
    assert [state.state for state in world.states.async_all("automation")] == ["on"] * 3

    memory = entry.runtime_data.engine.memory
    world.states.async_set("input_button.besuch", "2026-01-10T12:00:00+00:00")
    await world.async_block_till_done()
    assert memory.guest and memory.guest_until

    world.states.async_set("input_button.gute_nacht", "2026-01-10T22:00:00+00:00")
    await world.async_block_till_done()
    assert world.states.get("sensor.iqhome_haus").state == "nacht"

    world.states.async_set("sensor.iqhome_haus", "abwesend", {"grund": "alle weg"})
    await world.async_block_till_done()
    assert messages == ["Das Küchenfenster ist noch offen (alle weg)."]


def test_the_readme_names_what_there_is():
    for entity in ("sensor.iqhome_haus", "binary_sensor.iqhome_besuch"):
        assert entity in README
    actions = yaml.safe_load(
        (Path(__file__).parent.parent / "custom_components" / DOMAIN / "services.yaml").read_text()
    )
    assert set(re.findall(rf"`{DOMAIN}\.(\w+)`", README)) == set(actions)
