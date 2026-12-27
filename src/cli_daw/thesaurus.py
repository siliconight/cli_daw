"""Words for flavors, colors, textures and times, and what each of them does to a sound.

People describe sound with other senses: smoky, velvety, rusty, golden. Each of these is written here by hand as a few plain
moves: a mood and a density for the composer, small turns of the mix, and words of character for sound effects. Periods say who plays.
They are general traits of a time, such as its instruments and rhythms, and never of one artist or work.
Real, recorded players come first. Synths lead only where the word asks for them.
"""

from __future__ import annotations

import re
from typing import Any

from .vocabulary import Wishes, _folk

# Group: the words, what the composer does, how far the mix turns (in steps of revise.WISHES), and words for sound effects.
FLAVORS: dict[str, tuple[str, Wishes, dict[str, float], str]] = {
    # taste
    "sweet": (r"sugary|syrupy|honey(?:ed)?|caramel|candy|candied|vanilla|sugar", {"mood": ["warm", "hopeful"]}, {"bright": 0.3}, "soft clean"),
    "rich": (r"rich|melt(?:ed|ing)|chocolat(?:e|ey|y)|creamy|buttery|mahogany|velvet(?:y)?|plush|sumptuous|full[ -]bodied|decadent", {"mood": ["warm"], "density": 0.55}, {"bright": -0.7, "deep": 0.6}, "soft warm thick"),
    "sour": (r"sour|vinegary|acrid|curdled|rancid|pungent", {"mood": ["unsettling"]}, {"bright": 0.5, "deep": -0.4}, "sharp thin dirty"),
    "spicy": (r"spic(?:y|ed)|zesty|peppery|tangy|chil[il]i|fiery|cinnamon|ginger|zing(?:y)?", {"mood": ["energetic"]}, {"bright": 0.6, "space": -0.4}, "bright crunchy punchy"),
    "salty": (r"salty|briny|sea[ -]?salt|savou?ry|umami", {"mood": ["gritty"]}, {"deep": 0.3}, "crunchy dry"),
    "minty": (r"mint(?:y)?|menthol|eucalyptus|citrus(?:y)?|lemony", {"mood": ["bright", "cold"], "density": 0.35}, {"bright": 0.7, "deep": -0.4}, "bright clean crisp"),
    "boozy": (r"whisk(?:e)?y|bourbon|boozy|drunken|tipsy|wine|rum[ -]soaked|cognac", {"mood": ["melancholic", "warm"], "restraint": 0.5}, {"bright": -0.8, "deep": 0.3}, "warm muffled"),
    "juicy": (r"juicy|succulent|meaty|beefy", {"density": 0.55}, {"deep": 0.8, "bright": 0.2}, "juicy fat"),
    # touch
    "silky": (r"silk(?:y|en)?|satin(?:y)?|sleek|glossy|polished|slick", {"mood": ["warm"]}, {"bright": 0.3, "space": 0.3}, "smooth soft clean"),
    "fuzzy": (r"fuzz(?:y|ed)?|furry|bristly|scratchy|prickly|sandpaper|itchy|scuzzy", {"mood": ["gritty"]}, {"bright": -0.3, "deep": 0.4}, "distorted warm gritty"),
    "fluffy": (r"fluffy|feather(?:y|s)?|cotton(?:y)?|woolly|pillowy|cushioned|downy", {"mood": ["serene"], "density": 0.25, "restraint": 0.6}, {"bright": -0.6, "space": 0.4}, "soft light warm"),
    "jagged": (r"jagged|spik(?:y|ed)|thorny|barbed|serrated|splintered|razor[ -]sharp|pointy|angular", {"mood": ["aggressive", "tense"]}, {"bright": 0.7, "space": -0.5}, "sharp harsh crunchy"),
    "sticky": (r"sticky|gooey|slim(?:y|ed)|oily|greasy|gloopy|tar[ -]?like|swampy|boggy|oozing", {"mood": ["unsettling"], "restraint": 0.4}, {"bright": -0.8, "deep": 0.7}, "slimy thick"),
    "brittle": (r"brittle|fragile|frail|paper[ -]thin|eggshell|threadbare|wispy|gossamer", {"mood": ["melancholic"], "density": 0.2, "restraint": 0.7}, {"deep": -0.8, "bright": 0.3}, "thin light crackly"),
    "sturdy": (r"sturdy|solid|rock[ -]solid|robust|burly|hulking|thunderous|earth[ -]?shaking|colossal|mammoth", {"mood": ["energetic"], "density": 0.6}, {"deep": 1.0}, "heavy huge deep"),
    "guttural": (r"guttural|gravelly|throaty|growl(?:y|ing)|husky|gruff|raspy|bestial|snarling", {"mood": ["dark", "aggressive"]}, {"deep": 1.0, "bright": -0.7}, "deep distorted menacing"),
    # light and color
    "golden": (r"golden|gilded|amber|honeyed light|sunlit|sun[ -]?drenched|sun[ -]?kissed|radiant|gleaming", {"mood": ["warm", "hopeful"]}, {"bright": 0.4, "deep": 0.3, "space": 0.3}, "warm shiny"),
    "silver": (r"silver(?:y)?|pearly|pearl(?:escent)?|opalescent|iridescent|moonstone|platinum|crystalline|diamond", {"mood": ["cold", "dreamy"], "density": 0.3}, {"bright": 0.7, "space": 0.5}, "bright clean spacious"),
    "crimson": (r"crimson|scarlet|blood[ -]red|burgundy|ruby", {"mood": ["dark", "aggressive"]}, {"deep": 0.6, "bright": -0.3}, "dark heavy"),
    "deep blue": (r"deep blue|midnight blue|indigo|navy blue|cobalt|azure|sapphire|purple|violet|ultramarine", {"mood": ["dreamy", "melancholic"]}, {"bright": -0.5, "space": 0.6}, "dark spacious"),
    "pastel": (r"pastel|watercolou?r(?:ed|y)?|peachy|rosy|pale|baby blue|lavender", {"mood": ["serene", "hopeful"], "density": 0.3}, {"bright": -0.2, "space": 0.4}, "soft light clean"),
    "sepia": (r"sepia|monochrome|black[ -]and[ -]white|greyscale|grayscale|daguerreotype", {"mood": ["nostalgic", "melancholic"], "sounds": {"recorded": "all"}}, {"bright": -0.9, "deep": -0.4, "wide": -1.0}, "muffled thin"),
    "vivid": (r"vivid|technicolou?r|kaleidoscop\w+|saturated|dazzling|flamboyant|psychedelia", {"mood": ["bright", "energetic"], "density": 0.65}, {"wide": 0.8, "bright": 0.4}, "bright juicy"),
    # air, weather and temperature
    "smoky": (r"smok(?:y|ey|e[ -]filled)|sultry|bluesy|after[ -]hours|late[ -]night|husky[ -]voiced", {"mood": ["dark", "warm"], "restraint": 0.5}, {"bright": -0.8, "space": 0.3}, "warm muffled"),
    "misty": (r"mist(?:y)?|fog(?:gy)?|hazy|haze|cloudy|vaporous|steamy|blurry|smeared", {"mood": ["dreamy"], "density": 0.3}, {"bright": -0.7, "space": 1.0}, "distant muffled spacious"),
    "scorched": (r"scorch(?:ed|ing)|burning|blazing|parched|sun[ -]?baked|arid|dry as (?:dust|bone)|blistering", {"mood": ["tense", "gritty"], "restraint": 0.5}, {"space": -0.7, "bright": 0.4}, "dry crackly harsh"),
    "humid": (r"humid|muggy|balmy|sweltering|sticky heat|tropical heat|clammy", {"mood": ["warm", "tense"]}, {"bright": -0.6, "deep": 0.5, "space": 0.4}, "warm thick wet"),
    "frosty": (r"frosty|glacial|chilly|chilling|crisp|bracing|frostbitten|ice[ -]cold", {"mood": ["cold"], "density": 0.3}, {"bright": 0.6, "deep": -0.4, "space": 0.4}, "bright crisp thin"),
    "stormy": (r"tempestuous|blustery|windswept|turbulent|squally", {"mood": ["tense", "energetic"]}, {"deep": 0.5, "wide": 0.8}, "heavy gritty spacious"),
    # what it is made of
    "glassy": (r"glassy|glass[ -]like|porcelain|icicles?|chandelier|crystal", {"mood": ["cold", "dreamy"], "density": 0.3}, {"bright": 0.8, "deep": -0.4, "space": 0.4}, "bright clean sharp"),
    "wooden": (r"wooden|woody|oaken|oak|cedar|timber|birch|driftwood|mossy|bark[ -]like", {"mood": ["warm"], "sounds": {"recorded": "all"}}, {"bright": -0.4, "space": -0.4}, "warm dry"),
    "metallic": (r"metallic|tinny|steely|chrome|brassy|iron[ -]clad|corrugated|clangorous", {"mood": ["cold", "gritty"]}, {"bright": 0.6}, "sharp harsh"),
    "rusty": (r"rust(?:y|ed)|corroded|creaky|squeaky|weathered|weather[ -]beaten|decrepit|ramshackle|rickety|dilapidated|shabby|threadworn|worn(?:[ -]out)?|battered", {"mood": ["gritty", "nostalgic"], "sounds": {"recorded": "all"}}, {"bright": -0.4, "deep": -0.3}, "dirty gritty crunchy"),
    "leathery": (r"leather(?:y)?|suede|saddle[ -]worn|hide[ -]bound", {"mood": ["warm", "gritty"], "sounds": {"recorded": "all"}}, {"bright": -0.5, "deep": 0.4, "space": -0.4}, "warm dry thick"),
    "stony": (r"stony|granite|marble|craggy|monolithic|megalithic|cobbled|slate", {"mood": ["cold", "dark"], "restraint": 0.5}, {"deep": 0.6, "space": 0.6}, "heavy spacious"),
    "plastic": (r"plastic(?:ky)?|toy[ -]?like|cheap|bubble[ -]?gum|rubbery|cheesy|kitsch(?:y)?|tacky", {"mood": ["bright", "hopeful"]}, {"deep": -0.7, "space": -0.5}, "thin bright dry"),
    # room and distance
    "intimate": (r"close[ -]?up|up[ -]?close|bedside|whisper(?:ed|y|ing)?|hushed|confessional|unadorned|stripped[ -](?:back|down)", {"mood": ["serene"], "density": 0.2, "restraint": 0.7, "drums": False}, {"space": -0.8, "wide": -0.5}, "close dry soft"),
    "cavernous": (r"cavernous|echo(?:ey|ing)|reverberant|cathedral[ -]like|spacious|roomy|expansive|panoramic|sweeping|boundless|open[ -]air|wide[ -]open", {"density": 0.35}, {"space": 1.2, "wide": 0.8}, "echoing spacious"),
    "submerged": (r"submerged|watery|liquid|aquatic|drowned|drowning|sunken|murky|bubbl(?:y|ing)|fluid", {"mood": ["dreamy"]}, {"bright": -1.0, "space": 0.8}, "muffled dark wet"),
    "faraway": (r"far[ -]?away|far[ -]off|half[ -]remembered|ghostly|spectral|phantom|shadowy|distant memor(?:y|ies)", {"mood": ["nostalgic", "dreamy"], "density": 0.25}, {"space": 1.2, "bright": -0.6}, "distant muffled echoing"),
    # movement
    "swirling": (r"swirl(?:ing|y)|spinning|whirling|spiral(?:l?ing)?|dizzy(?:ing)?|vertiginous|woozy|swaying|undulating|rippling", {"mood": ["dreamy"], "chords": "vamp"}, {"wide": 0.8, "echo": 0.8}, "alive spacious"),
    "pulsing": (r"puls(?:ing|ating|e)|throbbing|heartbeat|hypnotic|trance[ -]?like|mesmeri[sz]ing|repetitive|motorik", {"mood": ["energetic"], "chords": "pedal"}, {"deep": 0.4, "echo": 0.6}, "alive punchy"),
    "bouncy": (r"bounc(?:y|ing)|springy|perky|peppy|zippy|jaunty|sprightly|skipping", {"mood": ["hopeful", "energetic"]}, {"space": -0.4, "bright": 0.3}, "light snappy"),
    "sluggish": (r"sluggish|lumbering|plodding|trudging|lethargic|drowsy|languid|lazy|unhurried", {"mood": ["melancholic"], "restraint": 0.5}, {"bright": -0.4, "speed": -1.0}, "slow heavy"),
    "breakneck": (r"breakneck|blistering pace|galloping|headlong|hurtling|feverish|manic", {"mood": ["energetic", "tense"]}, {"speed": 1.0, "space": -0.4}, "fast sharp"),
    "floating": (r"float(?:ing)?|drifting|hovering|weightless|buoyant|gliding", {"mood": ["dreamy"], "density": 0.25, "drums": False}, {"space": 0.8, "deep": -0.4}, "light spacious long"),
    # character
    "luxurious": (r"luxurious|opulent|lavish|expensive|upscale|classy|glamou?rous|glitzy|swanky|high[ -]end|lush", {"mood": ["warm"], "density": 0.55, "sounds": {"recorded": "all"}}, {"wide": 0.8, "space": 0.4, "deep": 0.3}, "smooth warm spacious"),
    "gothic": (r"gothic|vampiric|vampires?|macabre|funereal|sepulchral|crypt(?:s|ic)?|mausoleum", {"mood": ["dark", "melancholic"], "sounds": {"recorded": "all", "cast": {"pad": ["Renaissance organ", "Synth choir"]}}}, {"space": 1.0, "bright": -0.5}, "dark echoing sinister"),
    "stoic": (r"stoic|austere|spartan|aloof|solemn|stern|dignified|stately|reverent", {"mood": ["melancholic"], "density": 0.25, "restraint": 0.7}, {"bright": -0.3}, "calm dark"),
    "rugged": (r"rugged|salt[ -]of[ -]the[ -]earth|down[ -]to[ -]earth|homespun|hand[ -]?made|folksy|rough[ -]hewn|unpolished|ragged", {"mood": ["warm", "gritty"], "sounds": {"recorded": "all"}}, {"space": -0.4}, "organic gritty"),
    "pristine": (r"pristine|clean|spotless|crystal[ -]clear|immaculate|surgical|precise|hi[ -]?fi|studio[ -]quality", {}, {"bright": 0.4, "space": -0.4}, "clean clear"),
    "worn tape": (r"(?:worn |old |warbly )?(?:cassettes?|tapes?|vhs)|warbly|wobbly|washed[ -]?out|faded photograph|crackl(?:y|ing)|vinyl|(?:old |dusty )?records?|gramophones?|phonographs?|(?:old |am )radio|transistor radio", {"mood": ["nostalgic"]}, {"bright": -1.0, "deep": -0.3, "wide": -0.6}, "muffled warm crackly")}

# Times. Who played, on what, and how it moved: general traits, and real players wherever there are recordings of them.
_JAZZ: Wishes = {"template": "trip-hop", "band": "trio"}
PERIODS: dict[str, tuple[str, Wishes]] = {
    "antiquity": (r"antiquity|classical antiquity|babylon(?:ian)?|mesopotamia(?:n)?|bronze age|byzantine|phoenician|sumerian|iron age|dark ages", _folk("lyre", "D dorian", 84, "4/4", keys=["Medieval lyre"], perc=["Frame Drum"]) | {"mood": ["nostalgic"]}),
    "tudor": (r"tudor|elizabethan|jacobean|1[56]00s|(?:15|16)th[ -]century|minstrelsy|madrigals?", _folk("pick", "D dorian", 92, "3/4", keys=["Folk harp"], lead=["Violins, plucked"], perc=["Tambourine"]) | {"mood": ["nostalgic"]}),
    "rococo": (r"rococo|1700s|18th[ -]century|powdered wigs?|minuets?|galant|enlightenment", _folk("roll", "G major", 112, "3/4", keys=["Harpsichord"], lead=["Violins, plucked"]) | {"mood": ["bright"], "drums": False}),
    "regency": (r"regency|georgian era|1800s|19th[ -]century|edwardian|gaslight|gas[ -]?lamps?|belle [eé]poque|gilded age|turn of the century|18[0-9]0s|1900s|1910s|drawing room|parlou?r",
                {"template": "ambient", "band": "chamber", "bpm": 84, "meter": "3/4", "mood": ["nostalgic"], "drums": False, "sounds": {"recorded": "all"}}),
    "1920s": (r"1920s|(?:roaring )?twenties|'?20s|jazz age|prohibition|flappers?|speakeas(?:y|ies)|bootlegg\w+|charleston|art[ -]deco|gangsters?",
              _JAZZ | {"bpm": 116, "key": "F major", "mood": ["energetic", "nostalgic"], "sounds": {"recorded": "all", "cast": {"lead": ["Clarinet"], "keys": ["Player piano, old"], "bass": ["Double bass, plucked"]}}}),
    "1930s": (r"1930s|thirties|'?30s|great depression|dust ?bowl|hobos?|soup kitchens?", _folk("strum", "G major", 96, "4/4", lead=["Clarinet"], bass=["Double bass, plucked"]) | {"mood": ["melancholic", "warm"]}),
    "1940s": (r"1940s|forties|'?40s|wartime|home front|blackouts?|air raids?|big[ -]band era|hard[ -]?boiled",
              _JAZZ | {"bpm": 84, "key": "C minor", "mood": ["nostalgic", "dark"], "sounds": {"recorded": "all", "cast": {"lead": ["Trumpet, muted"], "keys": ["Living room piano"], "bass": ["Double bass, plucked"]}}}),
    "1950s": (r"1950s|fifties|'?50s|atomic age|atom ?punk|doo[ -]?wop|sock hops?|drive[ -]ins?|soda fountains?|jukebox(?:es)?|milkshakes?",
              _JAZZ | {"bpm": 108, "key": "C major", "mood": ["bright", "nostalgic"], "sounds": {"recorded": "all", "cast": {"lead": ["Vibraphone"], "bass": ["Double bass, plucked"]}}}),
    "1960s": (r"1960s|(?:swinging )?sixties|'?60s|go[ -]go|flower power|hippies?|summer of love|beatniks?|mod era",
              {"template": "trip-hop", "band": "electric", "bpm": 112, "key": "G mixolydian", "mood": ["bright", "nostalgic"], "sounds": {"recorded": "all", "cast": {"keys": ["Transistor organ"], "lead": ["Flute, expressive"], "perc": ["Tambourine"]}}}),
    "1970s": (r"1970s|seventies|'?70s|bell[ -]?bottoms?|shag carpet|muscle cars?|car chase (?:movie|film)s?|wah[ -]?wah",
              {"template": "trip-hop", "band": "electric", "groove": "funk", "bpm": 104, "key": "E dorian", "mood": ["warm", "energetic"], "sounds": {"recorded": "all", "cast": {"keys": ["FM clavinet"], "perc": ["Conga"]}}}),
    "1980s": (r"1980s|eighties|vhs era|shoulder pads|mall era", {"template": "synthwave", "mood": ["nostalgic", "energetic"]}),
    "1990s": (r"1990s|nineties|'?90s|dial[ -]?up|slackers?|gen[ -]?x", {"template": "trip-hop", "band": "electric", "groove": "boom-bap", "bpm": 88, "mood": ["nostalgic", "gritty"]}),
    "2000s": (r"2000s|two[ -]thousands|noughties|y2k|millennium|flip phones?", {"template": "synthwave", "band": "machines", "groove": "two-step", "bpm": 126, "mood": ["bright", "energetic"]}),
    "2010s": (r"2010s|twenty[ -]tens|modern day|contemporary|present[ -]day", {"band": "layered"}),
    "dieselpunk": (r"diesel ?punk|industrial revolution|interwar|smokestacks?|foundr(?:y|ies)|steel ?works", {"template": "synthwave", "band": "orchestra", "bpm": 104, "key": "C minor", "chords": "pedal", "mood": ["gritty", "tense"], "sounds": {"cast": {"perc": ["Anvil", "Brake drum"]}}}),
    "rayguns": (r"rayguns|retro[ -]?futur\w+|space age|raygun|ray guns?|world'?s fair|yesterday'?s tomorrow", {"template": "ambient", "mood": ["dreamy", "nostalgic"], "sounds": {"cast": {"lead": ["Vibraphone"]}}})}

_NOT = r"(?:\b(?:not|no|less|without|never)\s+(?:too\s+|so\s+|very\s+|any\s+)?)"
_FLAVORS = {name: re.compile(rf"\b(?:{row[0]}|{name})(?!\w|-eyed| echo| delay)") for name, row in FLAVORS.items()}
_REFUSED = {name: re.compile(rf"{_NOT}(?:{row[0]}|{name})(?!\w| echo| delay)") for name, row in FLAVORS.items()}
MOST = 3  # flavors in one request; more would cancel each other out


def _base(m: re.Match[str]) -> str:
    """Smokier and silkiest as smoky and silky, where that is a word from here."""
    word = f"{m[1]}y"
    return word if any(p.fullmatch(word) for p in _FLAVORS.values()) else m[0]


def simple(text: str) -> str:
    return re.sub(r"\b([a-z]{2,})(?:ier|iest)\b", _base, text.lower())


def find(text: str, refused: bool = False) -> list[str]:
    """The flavors that are named, in the order of the sentence. Those after "not" or "less" only if they are asked for."""
    text = simple(text)
    hits = sorted((m.start(), name) for name, pattern in _FLAVORS.items() if (m := pattern.search(text if refused else _REFUSED[name].sub(lambda x: " " * len(x[0]), text))))
    return [name for _, name in hits][:MOST]


def without(text: str) -> str:
    """The text with the words of flavor taken out."""
    text = simple(text)
    for name, pattern in _FLAVORS.items():
        text = pattern.sub(" ", _REFUSED[name].sub(" ", text))
    return text


def ahead(text: str) -> tuple[list[str], str]:
    """The flavors of a request, and the request without those of several words: in "sea salt" there is no sea, and "the jazz age" is a time.
    Single words stay for whoever else knows them, such as "ghostly" for a scene."""
    names, text = find(text), simple(text)
    for name, pattern in _FLAVORS.items():
        text = pattern.sub(lambda m: " " if re.search(r"[ -]", m[0]) else m[0], text)
    for name, (words, _) in PERIODS.items():
        text = re.sub(rf"\b(?:{words})(?!\w)", f" {name} ", text)
    return names, text


def color(spec: Wishes, names: list[str]) -> Wishes:
    """Add what the flavors ask of the composer, wherever the words did not already say something else."""
    for name in names:
        wants = FLAVORS[name][1]
        for key, value in wants.items():
            if key == "mood":
                spec["mood"] = [*spec.get("mood", []), *(m for m in value if m not in spec.get("mood", []) and m not in spec.get("avoid", []))]
            elif key == "sounds":
                mine = spec.get("sounds", {})
                cast = {**value.get("cast", {}), **mine.get("cast", {})}
                spec["sounds"] = {**value, **mine, **({"cast": cast} if cast else {})}
            else:
                spec.setdefault(key, value)
    return spec


def turns(names: list[str]) -> dict[str, float]:
    """How far each control of the mix turns, in steps. The first flavor that speaks of a control decides."""
    result: dict[str, float] = {}
    for name in names:
        for kind, amount in FLAVORS[name][2].items():
            result.setdefault(kind, amount)
    return result


def for_effects(text: str, known: Any) -> str:
    """A request for sound effects with flavors put into words of character. A word that a recipe or a recording knows by itself stays."""
    def said(m: re.Match[str], more: str) -> str:
        return m[0] if any(known(w) for w in m[0].split()) else more
    for name in find(text):
        text = _FLAVORS[name].sub(lambda m, more=FLAVORS[name][3]: said(m, more), text)
    return text
