"""The words for bows, arrows and other ranged weapons: each way to say it has to reach the right sound."""

import pytest

from cli_daw import naming
from cli_daw.fx import layered, ranged

SAID = {
    "bow_draw": [
        "stretching a longbow", "bow string pulled tight", "slowly drawing the bow",
        "bow draw", "drawing a bow", "bowstring stretching", "pulling back a bowstring", "a bow being drawn", "longbow creaking", "bow tension creak",
        "archer draws his bow"],
    "bow_loose": [
        "twanging bowstring", "letting an arrow fly from the bow", "bow fires", "loose arrow from a longbow",
        "bow release", "bowstring twang", "longbow shot", "arrow release", "releasing an arrow", "loosing an arrow", "firing an arrow", "longbow firing",
        "archer fires an arrow", "arrow launch", "arrow being fired"],
    "bow_draw_shot": [
        "archer draws and fires an arrow", "hunter with bow and arrow", "draw the bow, then release",
        "bow and arrow", "draw and release a bow", "drawing a bow and firing", "bow draw and release", "pull back the bow and let go",
        "draw, hold and release the bow", "a bow and arrow"],
    "crossbow_shot": [
        "crossbow twang", "someone fires a crossbow", "crossbow trigger", "hand crossbow shot",
        "crossbow shot", "crossbow firing", "a crossbow", "shooting a crossbow", "cross bow shot", "crossbow bolt fired", "heavy crossbow release"],
    "crossbow_load": [
        "span the crossbow", "reload the heavy crossbow", "crossbow loading sound",
        "crossbow reload", "loading a crossbow", "winding a crossbow", "crossbow cranking", "cocking a crossbow", "crossbow being loaded", "crossbow winch"],
    "arrow_nock": [
        "fit an arrow to the string", "nocked arrow",
        "nocking an arrow", "arrow nock", "putting an arrow on the string", "notching an arrow"],
    "arrow_quiver": [
        "reaching into a quiver", "leather quiver",
        "pulling an arrow from a quiver", "quiver rustle", "taking an arrow out of the quiver", "drawing an arrow", "grab an arrow"],
    "arrow_pass": [
        "arrows zipping past", "a fast arrow passes by", "arrows whooshing overhead", "arrow missing you",
        "arrow flying past", "arrow whoosh", "arrow flyby", "arrow whizzing by", "an arrow flies past your head", "arrow near miss",
        "arrow whistling through the air", "arrow in flight", "passing arrow"],
    "arrow_volley": [
        "volley of 100 arrows", "line of archers releasing", "archer volley",
        "volley of arrows", "arrow volley", "archers firing", "a hundred archers shooting", "many bows firing", "army of archers loosing arrows", "barrage of arrows"],
    "arrow_rain": [
        "shower of arrows", "arrows hailing down on the battlefield",
        "rain of arrows", "arrows raining down", "arrows falling all around", "hail of arrows", "arrows landing around", "arrow storm of arrows raining"],
    "arrow_flesh": [
        "arrow stabs into a shoulder", "enemy struck by arrow", "arrow hits a deer", "arrow pierces his neck", "wet arrow hit in flesh", "arrow headshot",
        "arrow hitting flesh", "arrow hits a body", "arrow hits an enemy", "arrow into flesh", "shot by an arrow", "arrow piercing a chest",
        "goblin hit by an arrow", "crossbow bolt hits a man", "arrow flesh impact", "arrow sticks in his leg"],
    "arrow_wood": [
        "arrow hits a barrel", "bullseye arrow hit", "arrow embeds in a wall", "arrow thunk into wood",
        "arrow hitting wood", "arrow hits a target", "arrow thud in a tree", "arrow into a door", "arrow sticking in wood", "arrow wood impact",
        "arrow striking a wooden post"],
    "arrow_shield": [
        "arrow stuck in a shield", "arrows against a wooden shield",
        "arrow hitting a shield", "arrow blocked by a shield", "arrow hits shield", "arrows thudding into shields", "shield struck by an arrow"],
    "arrow_armor": [
        "arrow pings off a helmet", "arrow hits chainmail", "arrow clanks on steel",
        "arrow bouncing off armor", "arrow glancing off plate", "arrow hits metal", "arrow hitting a helmet", "arrow ricochets off stone", "arrow deflected by armor"],
    "arrow_ground": [
        "arrow lands in mud", "arrow misses and hits the dirt",
        "arrow hits the ground", "arrow in the dirt", "arrow landing in grass", "arrow sticking in the ground"],
    "arrow_pull": [
        "pull the arrow out of his shoulder", "arrow being pulled out",
        "pulling an arrow out of a body", "removing an arrow from flesh", "arrow pulled out", "ripping an arrow out of his leg", "yank an arrow out"],
    "ballista_shot": [
        "huge ballista release", "ballista bolt launch",
        "ballista shot", "ballista firing", "a ballista"],
    "catapult_throw": [
        "catapult hurling a boulder", "mangonel",
        "catapult launch", "trebuchet", "catapult firing", "siege engine throwing a rock"],
    "blade_throw": [
        "hatchet thrown", "spinning dagger throw", "throw a spear",
        "throwing knife", "throwing axe", "thrown axe", "spinning axe through the air", "knife throw", "throwing a dagger", "javelin throw", "spear throw",
        "axe being thrown"],
    "sling_throw": [
        "david's sling", "whirling sling",
        "sling shot", "slingshot", "a sling throwing a stone", "swinging a sling", "bolas"],
}

MANY = [
        "medieval ranged weapon sounds", "bow and arrow sounds", "archery sounds", "a pack of bow and arrow sounds", "different ranged weapons",
        "archer sound effects", "medieval ranged weapons", "variety of ranged weapon sounds", "sounds for an archer"]

SOMETHING_ELSE = [
        "bow shot", "violin bow", "a bow tie", "the ship's bow hits a wave", "arrow key click", "menu arrow hover", "lightning bolt", "door bolt sliding",
        "a rainbow appears", "sword draw", "drawing a sword", "axe chop through bone", "axe hitting wood", "knife scraping bone", "gunshot", "laser bolt",
        "energy bolt impact", "heavy rain", "swinging a sword", "a hail storm", "quivering jelly", "spear stab", "knife stab", "shield block", "sword hits shield",
        "flying dragon", "flock of birds flying", "throw a grenade", "reload a gun", "winding a clock", "car passing by"]


@pytest.mark.parametrize(("name", "phrase"), [(n, p) for n, phrases in SAID.items() for p in phrases])
def test_every_way_to_say_it_reaches_the_right_sound(name, phrase):
    found = layered.asked(phrase)
    assert found and found[0].name == name
    assert ranged.whole_set(phrase) is None


@pytest.mark.parametrize("phrase", MANY)
def test_ranged_weapons_in_general_mean_all_of_them(phrase):
    assert ranged.whole_set(phrase) is not None


@pytest.mark.parametrize("phrase", SOMETHING_ELSE)
def test_other_things_with_these_names_are_left_alone(phrase):
    assert ranged.asked(phrase) is None and ranged.whole_set(phrase) is None


def test_every_weapon_has_a_sound_and_a_file_name_of_its_own():
    assert set(SAID) == set(ranged.WEAPONS) <= set(layered.LAYERED)
    names = [naming.effect(n, "medieval", False) for n in ranged.WEAPONS]
    assert len(set(names)) == len(names) and not naming.wrong([f"{n}_01.ogg" for n in names])
    assert naming.effect("arrow_shield", "game", False) == "SFX_Arrow_HitShield" and naming.effect("bow_draw", "game", False) == "SFX_Bow_Draw"


def test_the_and_inside_one_sound_does_not_split_it():
    assert "and" not in ranged.together("draw and release a bow").split()
    assert ranged.together("a sword and a bow") == "a sword and a bow"
