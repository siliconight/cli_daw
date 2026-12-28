"""The words for breaking bones: people say one thing in many ways, and each way has to reach the right sound."""

import pytest

from cli_daw.fx import bones, layered

SAID = {
    "bone_snap": [
        "finger snap", "breaking a finger", "a finger breaking", "broken finger", "wrist snapping", "snap his wrist", "toe crunch", "knuckles cracking",
        "quick bone snap", "a short dry bone crack", "small bone breaking", "tiny bone snap", "breaking his fingers", "thumb breaking", "snapped finger bone",
        "crack a knuckle", "his wrist breaks", "pinky finger crunch", "little bone cracks", "make a wrist break sound effect"],
    "bone_chop": [
        "axe chop through bone", "axe hitting bone", "axe bone chop", "chopping bone", "chop through bones", "cleaver through bone", "hacking through bone",
        "an axe cuts into bone", "bone chop", "axe into a skeleton's bone", "halberd smashing bone", "bone being chopped", "hatchet hitting a bone",
        "battle axe hacks into bone", "the axe bites into bone", "hewing bones with an axe", "chopping through a leg bone", "cleaving bone",
        "axe chops into his arm", "hatchet chopping into limbs"],
    "rib_crush": [
        "mace crushing ribs", "ribs breaking", "rib crack", "broken ribs", "crushed ribs", "ribcage collapsing", "hammer smashing bones", "mace hit on bone",
        "club breaking bones", "crushing bones", "bones being crushed", "breaking his ribs", "warhammer crushing a rib cage", "flail hitting bone",
        "war hammer breaks bones", "bone crush", "the mace crushes his rib cage", "rib breaking under a hammer", "stomach punch that breaks ribs",
        "heavy club to the ribs", "crushed bones", "blunt weapon on bone", "morningstar breaking bones", "flail shattering ribs"],
    "skull_split": [
        "skull bash", "skull crack", "skull crushed", "crushing a skull", "split his skull", "smash his head in", "head smash", "skull fracture", "skull breaking",
        "skull splitting open", "mace crushing a skull", "axe splitting a skull", "bash his head in", "cracked skull", "hammer to the skull", "caved in skull",
        "the orc's skull splits", "a warhammer caving in a skull", "crush the enemy's skull", "shattered skull", "skull popping", "crunchy skull smash",
        "axe to the head", "goblin head crushed", "club to the head"],
    "bone_splinter": [
        "bone splintering", "splintered bone", "leg breaking", "leg snap", "break his leg", "broken leg", "shin splinters", "thigh bone breaking", "knee snapping",
        "bone shards", "bone splinters", "splintering leg bone", "knee breaks", "snapped femur", "kneecap shattering", "ankle breaking", "elbow snap",
        "bones splintering apart", "shattered shin"],
    "spine_crackle": [
        "spine breaking", "spine crack", "break his spine", "broken back", "breaking his back", "neck snap", "snapping a neck", "neck break", "break his neck",
        "vertebrae cracking", "back breaking", "broken neck", "spine snapping", "snap the guard neck", "twisting his neck until it breaks", "cracked spine",
        "spine being broken", "backbone cracking", "breaks the ogre's back", "neck crack"],
    "limb_sever": [
        "chop his arm off", "cut off his arm", "arm chopped off", "severed limb", "sword cutting off a leg", "sword slicing through bone", "dismemberment",
        "dismember", "decapitation", "beheading", "behead him", "slice his head off", "cutting his head off", "lop off an arm", "limb cut off", "hack off a leg",
        "severing an arm", "sword through bone", "head chopped off", "limb torn off by a sword", "sword chops off a hand", "goblin arm sliced off",
        "heads being cut off", "legs hacked off", "cut the monster's head off", "slicing off fingers", "longsword cleaving through bone", "sever a head",
        "tearing an arm off", "ripping his leg off", "sword cutting through bone"],
    "bone_grind": [
        "bone grinding", "grinding bone", "blade grinding on bone", "sword twisting in bone", "sawing through bone", "scraping bone", "sword stuck in bone",
        "pulling an axe out of bone", "bone saw", "bone scraping", "twist the blade in the bone", "blade scraping against bone", "knife scraping bone",
        "blade stuck in the bone", "wrenching the sword from bone", "saw through the bone", "metal grinding against bone", "bones grinding together"],
    "bone_smear": [
        "long bone crunch", "smeared bone break", "dragged out bone crunch", "long bone break", "bone smear", "pulverized bone", "bones pulverized",
        "mangled bones", "drawn out bone break", "bones being mangled", "slow bone crunch", "a long wet bone crunch", "long drawn out bone crunch",
        "bones smeared across the floor", "pulverizing his skull", "mangled limbs", "long slow bone cracking"],
    "bone_finisher": [
        "finishing move", "finisher", "finishing blow", "execution", "killing blow", "final blow", "fatality", "death blow", "execution move", "brutal finisher",
        "kill move", "finish him", "a brutal finishing move", "deadly blow", "finish them", "killing strike", "gory execution", "final strike", "execute him"],
    "bone_break": [
        "bone break", "breaking bones", "bones breaking", "a bone cracking", "bone crack", "bone crunch", "bone snap", "broken bone", "bone fracture", "bones",
        "arm breaking", "break his arm", "a crunchy bone break", "heavy bone cracks", "snap a bone", "bones crack", "limb breaking", "5 bone breaks",
        "bone cracking in a cave", "breaking someone's bones"],
    "wet_bone_break": [
        "wet bone break", "gory bone crunch", "bloody bone snap", "juicy bone break", "wet bone crunch", "gooey bone break", "visceral bone break",
        "a wet crunchy bone snap", "bloody broken bones"],
}

MANY = [
        "bone breaks for a medieval hack and slash", "medieval bone breaks", "different bone breaks", "bone breaking sounds for a hack and slash game",
        "variety of bone breaks", "bone breaks for combat", "hack n slash bone breaks", "bone sounds for a melee game", "all kinds of broken bones",
        "bone breaks of different lengths", "various bone cracks", "10 different bone breaks", "bone break pack", "bone break sounds",
        "I need bone breaking sounds for my hack and slash game", "bone crunches for a medieval game", "a pack of bone breaks", "bone break sound effects",
        "20 bone breaks for a melee combat game", "bone snaps and cracks for hack & slash", "a variety of bone breaking sounds, long and short"]

SOMETHING_ELSE = [
        "bone dragon roar", "a treasure chest breaks", "a sword pulled from its sheath", "sword slash", "axe hitting wood", "chop wood", "hammer on metal",
        "axe chopping a tree", "mace hit on armor", "hammer hitting an anvil", "sword clash", "head shot", "a door cracks open", "door slams on the way back",
        "medieval battle sounds", "snapping twigs", "a stone splitting", "arrow hits a shield", "backpack", "final boss roar", "death scream", "leg armor clank",
        "heartbeat", "finger snap ui click", "cracking ice", "footsteps on bones", "saw cutting wood", "back door breaks", "skeleton rattling",
        "heads up notification", "a neck brace", "breaks a shield with his arm", "knight breaks down a door", "head of the table breaks", "the ship's hull cracks",
        "hand grenade explosion", "a hand opening a door", "hammer smashing glass", "axe splitting a log", "sword cuts a rope", "sword hits a shield",
        "a whip cracks", "arms dealer shop bell", "feet walking on broken glass", "cutting off the power", "taking off a helmet", "a long slow door creak",
        "crushing a can", "head butt", "footsteps breaking twigs", "jaws snapping", "a horse leg gallop", "dragon rips off a roof", "shoulder bag",
        "he takes his hat off his head", "dropping an axe on stone", "pull a sword out of stone", "long broken scream", "limb of a tree cracks",
        "the final hit of a drum"]


@pytest.mark.parametrize(("name", "phrase"), [(n, p) for n, phrases in SAID.items() for p in phrases])
def test_every_way_to_say_it_reaches_the_right_sound(name, phrase):
    found = layered.asked(phrase)
    assert found and found[0].name == name


@pytest.mark.parametrize("phrase", MANY)
def test_a_fight_or_a_pack_means_all_ten_kinds(phrase):
    assert bones.whole_set(phrase) is not None


@pytest.mark.parametrize("phrase", SOMETHING_ELSE)
def test_other_things_that_break_or_have_a_neck_are_not_bones(phrase):
    assert bones.asked(phrase) is None and bones.whole_set(phrase) is None


def test_what_else_was_said_is_kept():
    assert bones.asked("a scary skull crack in a cave") == ("skull_split", "scary cave")
    assert bones.asked("chop his arm off, wetter") == ("limb_sever", "wetter")
