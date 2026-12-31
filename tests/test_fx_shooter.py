"""The words for a gun fight: each way to say it has to reach the right sound, and leave the others alone."""

from argparse import Namespace

import pytest

from cli_daw.fx import commands, layered, shooter

SAID = {
    "bullet_dirt": ["bullet hitting dirt", "bullets hit the ground", "bullet impact dirt", "gunfire hitting sand"],
    "bullet_concrete": ["bullet hitting concrete", "bullet hits a brick wall", "rounds slamming into the wall", "concrete bullet impact", "bullets into stone"],
    "bullet_metal": ["bullet hitting steel", "bullet hits a car", "metal bullet impact", "rounds hitting a steel plate"],
    "bullet_wood": ["bullet hitting wood", "bullet hits a wooden door", "bullets going through a crate", "tree hit by a bullet"],
    "bullet_glass": ["bullet hitting glass", "bullet through a window", "window shot by a bullet"],
    "bullet_water": ["bullet hitting water", "bullets hitting the river"],
    "bullet_body": ["bullet hitting flesh", "bullet hits an enemy", "soldier hit by a bullet", "unarmored target"],
    "bullet_armor": ["bullet hitting body armor", "bullet hits a kevlar vest", "armored target hit", "bullet hits an armored soldier"],
    "bullet_helmet": ["helmet hit by a bullet", "bullet hitting a helmet", "helmet impact"],
    "bullet_ricochet": ["bullet ricochet", "ricochets", "bullet bouncing off metal"],
    "bullet_flyby": ["bullet passing by", "bullet whizzing past", "bullet flyby", "near miss", "bullets flying past the player"],
    "blunt_hit": ["heavy blunt impact", "blunt force hit"],
    "gun_suppressed": ["suppressed pistol shot", "silenced rifle", "a gun with a silencer"],
    "gun_dry_fire": ["dry fire", "empty gun click", "out of ammo", "trigger click"],
    "gun_misfire": ["weapon misfire", "gun jams", "jammed rifle"],
    "gun_reload": ["reload", "reloading a pistol", "gun reload", "reload the gun", "full reload"],
    "mag_release": ["magazine release", "releasing the magazine"],
    "mag_out": ["magazine removal", "taking the magazine out", "ejecting a mag"],
    "mag_in": ["magazine insertion", "inserting a magazine", "slamming in a new mag", "mag in"],
    "mag_drop": ["magazine hitting the ground", "dropping an empty magazine", "mag drop"],
    "slide_rack": ["pistol slide", "racking the slide", "cocking a gun", "pistol slide movement"],
    "bolt_cycle": ["rifle bolt", "bolt action cycling", "charging handle", "cocking a rifle"],
    "shotgun_pump": ["shotgun pump", "pumping a shotgun", "racking a shotgun"],
    "shell_load": ["loading a shotgun shell", "shells loaded one by one", "loading shells into a shotgun"],
    "casing_fall": ["shell casing hitting the floor", "bullet casings", "spent brass falling", "shells dropping on the floor"],
    "safety_switch": ["safety selector", "gun safety", "flicking the safety off"],
    "gun_pickup": ["weapon pickup", "picking up a rifle", "grabbing a gun"],
    "gun_holster": ["holstering a weapon", "weapon holster", "putting the gun away"],
    "gas_burst": ["gas discharge", "burst of gas", "pressure release"], "exhaust_vent": ["exhaust vent", "gas outtake"], "gas_leak": ["gas leak", "leaking pipe"],
    "piston_move": ["hydraulic piston", "hydraulics"], "pressure_equalize": ["pressure equalization", "airlock equalizing"], "steam_burst": ["steam release", "burst of steam"],
    "flashbang_blast": ["flashbang", "stun grenade"], "smoke_grenade": ["smoke grenade", "smoke bomb"], "electric_blast": ["electrical explosion", "transformer blowing up"],
    "vehicle_blast": ["vehicle explosion", "car explodes", "exploding truck"], "door_breach": ["door destruction", "breaking down a door", "door breach"],
    "wall_collapse": ["wall collapse", "building collapsing"], "metal_door_open": ["metal door opening", "opening a heavy steel door"], "door_kick": ["kicking a wooden door", "door kicked in"],
    "furniture_break": ["breaking furniture", "chair smashing"], "fence_hit": ["chain-link fence", "climbing a chain link fence"], "trash_can_hit": ["trash can collision", "garbage bin falling over"],
    "equipment_short": ["electrical equipment damage", "short circuit"], "vault_open": ["vault mechanism", "bank vault door opening"],
    "boot_mud": ["boots in mud", "bootstep in mud"], "hard_landing": ["landing heavily", "player landing heavily", "hard landing"], "ground_slide": ["player sliding", "sliding on the ground"],
    "tactical_gear": ["tactical gear movement", "soldier's gear"]}


@pytest.mark.parametrize(("words", "name"), [(w, name) for name, ways in SAID.items() for w in ways])
def test_each_way_to_say_it_finds_the_sound(words, name):
    found = layered.asked(words, other=True)
    assert found and found[0].name == name and not found[1].strip(" ,-") or found[0].name == name and set(found[1].split()) <= {"heavy", "new", "empty", "full", "one", "away", "down", "metal", "old", "wall", "plate", "door", "vest"}, found


@pytest.mark.parametrize("words", [
    "gunshot", "pistol shot", "rifle shot in the woods", "distant gunshots in the woods", "gunfire in a stone hall", "heavy machine gun burst", "shotgun blast", "grenade explosion", "explosion",
    "heavy boots on concrete", "footsteps in mud", "door opening", "wooden door closing", "laser gun shot", "sword hits a shield", "arrow hits a wall", "tank shot", "a table", "turtle shell",
    "magazine page turning", "a window opening", "waterslide", "player lands softly", "rain on a metal roof", "train passing by"])
def test_other_things_keep_their_own_sound(words):
    assert shooter.asked(words) is None


def test_every_sound_can_be_said_and_belongs_to_a_group():
    assert set(SAID) == {*shooter.ALL, "gun_reload"} == {n for n, _ in shooter._RULES}
    assert set(SAID) <= set(layered.LAYERED)


@pytest.mark.parametrize(("words", "names"), [
    ("fps sound effects", shooter.ALL), ("sounds for a tactical shooter", shooter.ALL), ("bullet impact sounds", shooter.IMPACTS), ("reload sounds", shooter.RELOADS), ("weapon handling sounds", shooter.HANDLING), ("shooter", None), ("gunshot sounds", None)])
def test_a_whole_group_can_be_asked_for(words, names):
    found = shooter.whole_set(words)
    assert (found and found[1]) == names


def test_a_group_and_a_list_are_made(tmp_path):
    def asks(where, text):
        return commands.make(Namespace(project=str(tmp_path / where), text=text, count=1, seconds=None, name=None, seed=1))[1]
    group = asks("a", "bullet impact sounds")
    assert [f["family"] for f in group["families"]] == shooter.IMPACTS and not group["unknown"]
    several = asks("b", "magazine removal, a distant bullet ricochet and a metal door opening in a tunnel")
    assert sorted(f["family"] for f in several["families"]) == ["bullet_ricochet", "mag_out", "metal_door_open"] and not several["unknown"]


def test_things_happen_in_their_order():
    """What falls, falls after the blow, and a weapon goes home after it was opened."""
    def begins(name):
        return {x["id"]: x.get("at", 0) for x in layered.build(name, 1, 0, {})["layers"]}
    for name in ("bullet_dirt", "bullet_concrete", "bullet_wood", "door_breach", "wall_collapse"):
        assert begins(name)["debris"] > begins(name)["mass"] + 0.01, name
    pump, reload = begins("shotgun_pump"), begins("gun_reload")
    assert pump["release_1"] < pump["back_1"] < pump["home_1"] and reload["latch_1"] < reload["seat_1"] < reload["home_1"]
