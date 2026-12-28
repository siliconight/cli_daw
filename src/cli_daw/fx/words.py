"""Other names for the sounds there are, and an honest list of those there are not.

`SAY` puts a request into words that a recipe knows, because recipes have recordings and are always the better choice. `BASIC` leads to one
of the basic sounds, for things that have no recipe. `MISSING` names what nobody here can make well: a dog or a crowd needs a recording, and
until there is a free one the answer is no, with a reason. Every target is checked by tests/test_fx_words.py.
"""

from __future__ import annotations

import re
from typing import Any

from .. import thesaurus

SAY: tuple[tuple[str, str], ...] = (
    (r"zombies?(?: (?:groans?|moans?|growls?|sounds?|attacks?|noises?))?|undead(?: groans?)?", "creature growl"),
    (r"(?:wolf|wolves|werewolf)(?: (?:howl\w*|growl\w*))?|howling", "creature howl"),
    (r"muskets?(?: (?:shots?|fire|firing))?|sniper(?: rifle)?(?: shots?)?|flintlock", "rifle shot"),
    (r"mini ?guns?|gatling(?: guns?)?|machine ?guns?(?: fire| burst)?", "automatic gunshot burst"),
    (r"cannons? (?:fire|shots?|blasts?|firing)|artillery|mortars?(?: fire)?|c4|dynamite|landmines?", "explosion"),
    (r"(?:laser|plasma) (?:rifles?|guns?|pistols?|cannons?)", "laser"), (r"(?:wooden|metal|iron|steel|round) shields?", "armor"), (r"rocket(?: launcher)?s?|missiles?|rpgs?", "whoosh and explosion"),
    (r"(?:bare )?fists?(?: (?:hit|strik|punch)\w*)?(?: (?:clothing|clothes|a body))*", "punch"), (r"(?:sneakers?|shoes|boots)(?= on\b)", "footsteps"),
    (r"(?:high[ -])?heels", "footsteps"), (r"barefoot|bare feet", "soft footsteps"),
    (r"fire ?works?|firecrackers?", "distant crackling explosion"),
    (r"map (?:unfold\w*|open\w*)|unfold\w* (?:a )?map|scrolls? (?:open\w*|unroll\w*)|crumpl\w+(?: paper)?|cards? (?:shuffl\w+|flip\w*|deal\w*)|shuffl\w+ cards?", "paper rustle"),
    (r"(?:page|book)s? (?:turn|flip|open)\w*|(?:turn|flip)\w* (?:a |the )?pages?", "page paper"),
    (r"chains?(?: (?:rattl\w+|clank\w*|drag\w*))?|shackles", "chainmail rattle"),
    (r"(?:crawl|walk|runn?)ing through (?:the )?(?:leaves|bushes)|(?:dry |rustling )?leaves|bush(?:es)?(?: rustl\w+)?|foliage", "undergrowth"),
    (r"(?:glass )?(?:bottles?|jars?|vases?|mirrors?|windows?) (?:break|shatter|smash|crash)\w*|(?:break|shatter|smash)\w* (?:a |the )?(?:bottle|jar|vase|mirror|window)s?", "glass shatter"),
    (r"(?:elevator |bell )?dings?|chimes?|doorbells?|(?:quest |mission |task )(?:complete\w*|accept\w*|done)|achievements?(?: unlock\w*)?|level(?:s|ed|ing)?[ -]?up|unlock(?:ed)? (?:skill|item|achievement)", "bright confirm"),
    (r"(?:cash register|purchase\w*|buy(?:ing)?|sell(?:ing)?|money|gold coins?|(?:pick\w* up |collect\w* )(?:gold |the )?(?:coins?|gold|gems?))(?: sounds?)?", "coin pickup"),
    (r"(?:body )?kick(?:s|ing|ed)?(?: to the body)?|slap(?:s|ping|ped)?|uppercuts?|head ?butts?|body ?slams?|tackles?", "punch"),
    (r"blood splatter\w*|splatter\w*|gore splat\w*|stab(?:s|bed|bing)?|flesh wounds?|decapitat\w+", "gory flesh hit"),
    (r"(?:axe|spear|hammer|mace|club|bat|golf) (?:throw|swing)\w*|throw\w* (?:an? )?(?:axe|spear|knife)|catapults?(?: launch\w*)?|bats? swing\w*|wings? flap\w*|flap\w* wings?", "heavy whoosh"),
    (r"(?:axe|pickaxe|hammer|mace) (?:hit|strik|on)\w*(?: (?:the |an? )?(?:stone|rock|metal|anvil|ground))?|mining|jack ?hammers?", "metal impact"),
    (r"(?:crawl|slither)ing(?: monster)?|tentacles?(?: slither\w*)?|slimes?(?: (?:mov\w+|jump\w*))?|squish(?:es)?", "slimy creature"),
    (r"train passing|trucks? passing|cars? passing|jets?(?: fly\w*)?(?: overhead)?", "passing"),
    (r"force[ -]?fields?(?: (?:on|up|hum))?|energy barriers?", "shield hum"),
    (r"(?:ocean|sea) ambience|seaside|seashore|coast", "sea"), (r"(?:forest|jungle|nature|night|outdoor)(?: at night)? ambien(?:ce|t)|forest at night", "woods"))

BASIC: tuple[tuple[str, str], ...] = (
    (r"(?:treasure )?chests?(?: (?:open\w*|creak\w*))?|(?:open\w* )(?:a |the )?(?:treasure )?chest", "chest_open"), (r"drawers?(?: open\w*)?|cabinet(?: open\w*)?", "drawer_open"),
    (r"power(?:ing)?[ -]?down|shut(?:ting)?[ -]?down|game over|turn(?:ing)? off", "power_down"), (r"power(?:ing)?[ -]?up|charg(?:e|ing)(?: up)?|booting|start[ -]?up", "energy_charge"),
    (r"(?:health |mana |magic )?potions?(?: drink\w*)?|drink(?:s|ing)?(?: a)?(?: potion)?|med ?kits?|bandages?", "health_pickup"),
    (r"birds?(?: (?:chirp\w*|sing\w*|song|calls?|tweet\w*))?|birdsong|tweet\w*|seagulls?", "bird_call"), (r"crickets?|cicadas?|insects?(?: buzz\w*)?|bees?(?: swarm\w*| buzz\w*)?|flies|mosquitos?|buzzing|swarms?|swamp ambien(?:ce|t)|swamps?", "insect_loop"),
    (r"frogs?(?: (?:croak\w*|ribbit\w*))?|toads?", "croak"), (r"snakes?(?: hiss\w*)?|hiss(?:es|ing)?|cat hiss", "hiss"),
    (r"air ?locks?(?: hiss\w*| open\w*)?|steam(?: (?:release\w*|hiss\w*|vent\w*|burst\w*))?|(?:gas|air) (?:leaks?|release)|decompress\w*", "pressure_hatch"),
    (r"clocks?(?: tick\w*)?|ticking|metronomes?|tick[ -]?tock", "wooden_tick"), (r"computers?(?: (?:beep\w*|process\w*|think\w*))?|count ?down(?: beeps?)?|data(?: process\w*)?", "computer_thinking"),
    (r"robots? (?:voices?|beep\w*|talk\w*|speak\w*|chirp\w*)(?: beep\w*)?|droids?|beeps?|bleeps?", "robot_chirp"), (r"gears?(?: (?:turn|grind|rattl)\w*)?|cogs?|clockwork|winch(?:es)?|fishing reels?", "gear_rattle"),
    (r"(?:electric(?:al|ity)? )?sparks?(?: fly\w*)?|electricity|electric shocks?|tasers?|zapping", "spark"), (r"bubbl(?:es?|ing)(?: underwater)?|lava(?: (?:bubbl\w*|flow\w*))?|cauldrons?|potion brewing|brewing", "bubbling_loop"),
    (r"earthquakes?(?: rumbl\w*)?|rumbl(?:e|es|ing)|avalanches?|land ?slides?|trees? fall\w*|falling trees?|buildings? (?:collaps|fall)\w*|collaps\w+|cave-?ins?", "collapse"),
    (r"(?:chop|cut|saw)(?:s|p?ing)?(?: down)?(?: (?:wood|a tree|trees|logs?))|woodcutting|lumberjacks?|axe hits? wood", "wood_impact"), (r"(?:double |player |character )?jump(?:s|ing)?", "jump"),
    (r"land(?:s|ing)?(?: on (?:the )?(?:ground|grass|feet))?", "land_light"), (r"sci[ -]?fi doors?(?: open\w*)?|(?:space ?ship|futuristic|automatic) doors?", "future_door"), (r"sliding doors?|(?:stone )?doors? (?:slid|grind)\w*", "sliding_door"),
    (r"(?:power )?slid(?:e|es|ing)", "slide_loop"), (r"ladders?|climb(?:s|ing)?(?: (?:a |the )?(?:ladder|rope|wall))?", "ladder_climb"), (r"skeletons?(?: bones?)?(?: rattl\w*)?|bones? rattl\w*", "wood_snap"),
    (r"(?:wood(?:en)? )?planks? (?:snap|break|crack)\w*", "wood_snap"), (r"(?:metal )?sheets? (?:bend|buckl|warp)\w*|metal (?:bend|buckl|warp)\w*", "metal_buckle"),
    (r"(?:ceramic|porcelain|clay|pottery|plates?|mugs?)(?: \w+)? (?:smash|shatter|break)\w*", "ceramic_shatter"),
    (r"whips?(?: crack\w*)?|rope snap\w*|cables? snap\w*", "cable_snap"), (r"reload(?:s|ing)?(?: (?:a |the )?\w+)?|magazine|cock(?:ing)? (?:a |the )?gun", "reload"), (r"empty (?:gun|magazine|chamber)(?: click)?|dry[ -]?fire|out of ammo", "dry_fire"),
    (r"(?:shell|bullet) casings?(?: (?:fall|drop)\w*)?|casings?|shell drop", "shell_casing"), (r"(?:bullet )?ricochets?(?:ing)?", "ricochet"), (r"bullets? (?:whizz?|fly|pass|flying|past|whistl)\w*(?: past| by)?|(?:whizzing|near miss) bullets?|near miss", "bullet_pass"),
    (r"(?:silenced|suppressed)(?: (?:pistol|gun|rifle|weapon))?(?: shots?)?|silencers?", "silenced_shot"), (r"(?:ice|freez\w+|frost)(?: (?:spell|magic|blast|bolt))|freez(?:e|es|ing)|frozen", "spell_ice"), (r"(?:lightning|electric) (?:spell|magic|bolt)", "spell_lightning"),
    (r"poison(?:ed|ing)?(?: (?:cloud|gas|spell))?|acid", "poison"), (r"summon(?:s|ing)?(?: (?:a |the )?(?:demon|monster|creature|spell))?", "summon"), (r"curs(?:e|es|ed)(?: spell)?|hex", "curse"), (r"dispel\w*|debuff", "dispel"), (r"(?:magic )?sparkl(?:e|es|ing)|twinkl\w+|fairy dust", "heal"),
    (r"objectives?(?: updat\w*)?|new quest|quest(?: start\w*)?", "objective_update"), (r"checkpoints?|sav(?:e|ing)(?: (?:the )?game)?|save point", "checkpoint"), (r"(?:item |weapon |armor )?equip(?:s|ped|ping)?(?: (?:an? )?(?:item|weapon|armor))?", "item_equipped"),
    (r"inventory full", "inventory_full"), (r"inventory close\w*|close (?:the )?(?:inventory|map|window)", "panel_close"), (r"inventory(?: open\w*)?|open (?:the )?(?:inventory|map|window)|pop[ -]?ups?", "panel_open"),
    (r"keys? (?:in (?:a |the )?)?(?:lock|turn|jingl)\w*|lock ?pick\w*|(?:un)?lock(?:s|ed|ing)?(?: (?:a |the )?door)?|padlocks?|pick\w* (?:a |the )?lock|jail cell(?: door)?|safe (?:open\w*|crack\w*)", "mechanical_lock"),
    (r"(?:wooden )?(?:crates?|barrels?|box(?:es)?) (?:smash|break|crash|destroy|shatter)\w*|(?:smash|break|destroy)\w* (?:a |the )?(?:crate|barrel|box)", "crate_break"), (r"barrels? roll\w*|roll(?:s|ing)?(?: barrel)?|dodge(?: roll)?", "body_roll"),
    (r"(?:metal )?pipes?(?: (?:fall|clang|hit)\w*)?|clang(?:ing|s)?|pots? and pans?|frying pans?", "metal_clang"), (r"(?:tv|television|white|radio) (?:static|noise)|static|radio(?: tun\w*)?", "radio_static_loop"), (r"walkie[ -]?talkies?|radio (?:chatter|squelch)|intercoms?", "radio_squelch"),
    (r"(?:cook(?:ing)?|fry(?:ing)?|grill(?:ing)?|bacon)(?: siz\w*)?|sizzl\w*|boil(?:s|ing)?|kettles?", "boiling_loop"), (r"pour(?:s|ing)?(?: (?:a |the )?(?:water|drink|wine|beer|glass))?|fill\w* a glass", "pour"),
    (r"(?:basket ?ball|football|soccer|tennis|rubber|beach )? ?balls? (?:bounc|kick|hit)\w*|(?:basketball|football|soccer|tennis)(?: (?:bounc|kick|hit)\w*)?|bounc(?:e|es|ing|y)", "rubber_bounce"),
    (r"ice (?:crack|break|shatter)\w*|cracking ice|ice cubes?(?: in a glass)?", "ice_crack"), (r"hail(?:s|ing|stones?)?", "hail_loop"), (r"swim(?:s|ming)?|paddl(?:e|ing)|row(?:ing)?", "swim_stroke"), (r"rocks? (?:crumbl|slid)\w*|crumbling(?: wall)?s?|digging(?: with a shovel)?|shovels?", "rock_crumble"),
    (r"(?:dialogue|dialog|text|typing text)(?: dialogue)? blips?|text (?:typing|scroll\w*)|typewriters?|dialogue text", "text_tick"), (r"keyboards?(?: typ\w*| click\w*)?|typing", "hard_button_click"), (r"camera(?: shutter)?|shutters?|levers?(?: pull\w*)?|pull\w* (?:a |the )?lever|switch(?:es)?(?: flip\w*)?|light ?switch", "relay_switch"),
    (r"(?:ceiling )?fans?|ventilat\w+|air condition\w*|vents?|vacuum(?: cleaner)?s?", "fan_loop"), (r"generators?|washing machines?|refrigerators?|fridges?", "generator_loop"), (r"electric (?:motor|drill|car)s?|drill(?:s|ing)?|power tools?|winch motor", "electric_motor_loop"), (r"servos?|robot (?:arm|mov)\w*", "servo"), (r"pistons?|hydraulics?", "pneumatic_piston"),
    (r"(?:horror|dark|scary|eerie|creepy) (?:drone|ambien(?:ce|t))|space ambien(?:ce|t)|alien (?:ambien(?:ce|t)|planet)|drones?|ufos?(?: \w+)?|flying saucers?", "alien_loop"),
    (r"(?:room|office|indoor|house|restaurant)(?: tone| ambien(?:ce|t))|room tone", "room_tone_loop"), (r"cave ambien(?:ce|t)", "cave_loop"), (r"cav(?:e|ern) drips?|dripp?ing(?: (?:tap|faucet|water))?|leaky (?:tap|faucet|pipe)", "dripping_loop"), (r"(?:factory|industrial|machine) ambien(?:ce|t)|factor(?:y|ies)", "industrial_loop"), (r"underwater(?: ambien(?:ce|t))?|submarine ambien(?:ce|t)", "underwater_loop"),
    (r"jump ?scares?|stingers?", "transition_impact"), (r"glitch(?:es|y|ing)?|malfunction\w*|short circuits?", "malfunction"), (r"scann?(?:er|ing|s)?|radars?|sonar", "scanner"), (r"(?:car |tire |tyre )?skid\w*(?: tires?)?|screech\w* tires?|drift(?:s|ing)?|tires? (?:screech|squeal)\w*", "tire_skid"),
    (r"brak(?:e|es|ing)(?: squeal\w*)?", "brake_squeal"), (r"(?:car|engine|motor) (?:start\w*|ignition)|start\w* (?:a |the )?(?:car|engine)", "engine_start"), (r"(?:car|engine) (?:accelerat|rev)\w*|revving", "engine_accelerate"), (r"torch(?:es)? (?:ignit|light)\w*|match(?:es)? (?:strik|light)\w*|light\w* (?:a )?(?:match|torch|candle)", "torch_ignite"), (r"candles?", "candle_loop"),
    (r"sighs?|exhal\w+|inhal\w+|panting|breath(?:e|s)", "breath"), (r"shower(?:s|ing)?|fountains?|toilets?(?: flush\w*)?|faucets?|(?:running )?taps?", "stream_loop"))

NEVER = r"(?:car|ship|air|fog|train)[ -]?horns?|train whistles?|slot machines?|spiders? crawling|dice"  # these hold the name of something else
MISSING = (r"dogs?|bark(?:s|ing)?|cats?|meow\w*|purr\w*|horses?|gallop\w*|neigh\w*|cows?|sheep|pigs?|chickens?|roosters?|owls?|lions?|tigers?|monkeys?|elephants?|rats?|mice|mouse squeaks?|whales?|"
           r"bab(?:y|ies)|child(?:ren)?|kids?|giggl\w+|crowds?|cheer(?:s|ing)?|applause|clapping|audience|murmur\w*|whisper\w*|snor(?:e|es|ing)|sneez\w*|kiss(?:es)?|eat(?:s|ing)?|chew\w*|"
           r"(?:church )?bells?|phones?|ring ?tones?|helicopters?|trains?|whistles?|(?:car |ship |air |fog )?horns?|chain ?saws?|lawn ?mowers?|vinyl|popcorn|balloons?|dice|creak\w*|hinges?|squeak\w*|markets?|taverns?|stadiums?|pinball|slot machines?|spiders?")
_SAY = [(re.compile(rf"\b(?:{p})\b"), to) for p, to in SAY]
_BASIC = [(re.compile(rf"\b(?:{p})\b"), to) for p, to in BASIC]
_NEVER = re.compile(rf"\b(?:{NEVER})\b")
_MISSING = re.compile(rf"\b(?:{MISSING})\b")


def plain(text: str) -> str:
    """The request with other names replaced by those that the recipes know."""
    text = " ".join(text.lower().split())
    for pattern, to in _SAY:
        text = pattern.sub(to, text)
    return text


def flavored(text: str, library: dict[str, Any]) -> str:
    """As `plain`, with words such as "velvety" or "rusty" turned into the character they ask for. What a recording is called stays."""
    from .recipes import _KNOWN, _root
    tags = {t for i in library.values() for t in i["tags"]}
    return thesaurus.for_effects(plain(text), lambda w: _root(w, _KNOWN) or _root(w, tags))


def basic(text: str) -> tuple[str, str] | None:
    """The basic sound that is meant, with the words that say more about it. The longest name that fits wins, and the first of equals."""
    hits = [(m, name) for pattern, name in _BASIC for m in [pattern.search(text.lower())] if m]
    if not hits:
        return None
    m, name = max(hits, key=lambda h: len(h[0][0]))
    return name, " ".join(f"{text[:m.start()]} {text[m.end():]}".split())


def known(text: str, kind: str | None) -> tuple[str, str] | None:
    """The basic sound for one request, unless a recipe knows it better: a recipe wins over a single word, and "a car skidding" is not an engine."""
    found = basic(text)
    if found and kind and len(text.split()) - len(found[1].split()) < 2:
        return None
    return found


def missing(text: str, kind: str | None = None) -> list[str]:
    """What these words ask for that there is no recording of. Beside a sound that is known, only what could be mistaken for it."""
    return list(dict.fromkeys(m[0] for m in (_NEVER if kind else _MISSING).finditer(text.lower())))
