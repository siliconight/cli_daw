"""The words of a request, and what each of them does to the music.

Three lists. SCENES say what happens: how much it moves and what music it asks for. PLACES say where or when it happens: they color every
piece, and many of them bring players of their own, so that a circus sounds like one and not only like a mood. STYLES and INSTRUMENTS are
named directly, and win over both. Everything here is a plain rule written by hand. To teach a word, add it to the pattern it belongs to;
tests/test_vocabulary.py checks that every word changes the music.

A place is played by the nearest recordings there are, and does not claim more: the plucked zither for East Asia is a Vietnamese one.
"""

from __future__ import annotations

from typing import Any

Wishes = dict[str, Any]


def _folk(guitar: str, key: str, bpm: int, meter: str = "", **cast: list[str]) -> Wishes:
    return {"template": "folk", "band": "folk", "guitar": guitar, "key": key, "bpm": bpm, **({"meter": meter} if meter else {}), **({"sounds": {"cast": cast}} if cast else {})}


# Scene: the words for it, how much it moves (0 to 1), and what music it asks for.
SCENES: dict[str, tuple[str, float, Wishes]] = {
    "battle": (r"battles?|battlefields?|combat|fight(?:s|ing)?|wars?(?! drums)|warfare|dogfights?|boss(?:es)?(?: fights?)?|attack(?:s|ed|ing)?|showdowns?|standoffs?|duels?|raids?|invasions?|invaders?|invad\w+|"
               r"gladiators?|arenas?|defen[sc]e|defend\w*|assaults?|ambush(?:es)?|kaiju|clash(?:es)?|skirmish(?:es)?|gunfights?|shoot-?outs?", 1.0,
               {"template": "synthwave", "band": "machines", "bpm": 128, "mood": ["tense", "aggressive"], "key": "D minor", "groove": "four",
                "chords": "loop", "density": 0.6, "purpose": "listen", "shape": "journey"}),
    "chase": (r"chas(?:e|es|ing)|race|races|racing|escap(?:e|es|ing)|pursuit|getaways?|high speed|on the run|running away|fleeing", 0.95,
              {"template": "synthwave", "band": "machines", "bpm": 136, "mood": ["tense", "energetic"], "key": "E minor", "chords": "pedal",
               "groove": "four", "density": 0.6, "purpose": "listen", "shape": "build"}),
    "countdown": (r"count ?downs?|timers?|time(?: is)? running out|running out(?: of time)?|bombs?|defus\w+|deadlines?|ticking|against the clock|hurry\w*|rescu(?:e|es|ing)|evacuat\w+|emergenc(?:y|ies)|sabotage", 0.9,
                  {"template": "synthwave", "band": "machines", "bpm": 120, "mood": ["tense", "cold"], "key": "C minor", "chords": "drone", "groove": "four", "density": 0.35, "purpose": "listen", "shape": "build"}),
    "storm": (r"storms?|thunder(?:storms?)?|lightning|hurricanes?|tornado(?:es)?|tsunami|avalanches?|earthquakes?|erupt\w+|disasters?", 0.8,
              {"template": "synthwave", "bpm": 112, "mood": ["tense", "energetic"], "key": "D minor", "chords": "pedal", "purpose": "listen", "shape": "build"}),
    "victory": (r"victor(?:y|ious)|triumph(?:ant)?|win(?:s|ning)?|champions?|trophy|trophies|coronations?|crowned", 0.8,
                {"template": "synthwave", "mood": ["hopeful", "bright"], "key": "D major", "bpm": 104}),
    "hero": (r"super ?hero(?:es)?|saves? the (?:world|day)|chosen one|legends?|legendary", 0.8,
             {"template": "synthwave", "band": "orchestra", "bpm": 116, "mood": ["hopeful", "energetic"], "key": "D major", "purpose": "listen", "shape": "journey"}),
    "reward": (r"level(?:s|ed|ing)?[ -]up|achievements?|rewards?|unlock(?:s|ed|ing)?|power[ -]?ups?|mission complete|quest complete|jackpots?|bonus(?:es)?|(?:treasure )?chests?|loot", 0.7,
               {"template": "synthwave", "mood": ["hopeful", "bright"], "key": "C major", "bpm": 120, "shape": "sting"}),
    "march": (r"marching bands?|brass bands?|march(?:es|ing)?|military|soldiers|arm(?:y|ies)|troops?|trench(?:es)?|parades?|regiments?|navy|marines?|generals?|barracks", 0.7,
              {"template": "synthwave", "band": "orchestra", "bpm": 104, "mood": ["tense", "hopeful"], "key": "C minor", "purpose": "listen"}),
    "sport": (r"sports?|soccer|football|basketball|baseball|hockey|tennis|boxing|skat(?:e|es|ing|er|ers|eboard\w*)|snowboard\w*|train(?:ing|s)? montage|training|montages?|work-?outs?|gyms?|fitness|jogging|"
              r"olympics?|championships?|tournaments?|match(?:es)?|hype|stadiums?", 0.7,
              {"template": "folk", "band": "folk", "guitar": "rock", "bpm": 126, "mood": ["energetic", "hopeful"], "key": "E mixolydian", "purpose": "listen"}),
    "flight": (r"fly(?:ing)?|flights?|soar(?:s|ing)?|airships?|take-?offs?|lift-?offs?|launch(?:es|ing)?|landings?|gliders?|reveals?|summits?|awe|heights", 0.6,
               {"template": "synthwave", "band": "orchestra", "bpm": 92, "mood": ["hopeful", "dreamy"], "key": "D lydian", "purpose": "listen", "shape": "build"}),
    "party": (r"celebrat(?:e|es|ing|ion|ions)|birthdays?|festivals?|parties|party|fireworks?|new year(?:'s)?(?: eve)?", 0.6,
              {"template": "trip-hop", "band": "electric", "groove": "funk", "bpm": 108, "mood": ["energetic", "warm"], "key": "F mixolydian", "purpose": "dance"}),
    "villain": (r"villains?|evil|mad scientists?|necromancers?|overlords?|dark lord|tyrants?|nemesis|antagonists?|traitors?|betray(?:al|ed|s)?|conspirac(?:y|ies)|corrupt(?:ed|ion)?|schem(?:e|es|ing)", 0.45,
                {"template": "ambient", "band": "orchestra", "bpm": 72, "mood": ["dark", "unsettling"], "key": "C minor", "chords": "descent", "purpose": "listen"}),
    "heist": (r"heists?|thie(?:f|ves)|robber(?:y|ies)|robbers?|bank jobs?|burglars?|con artists?|pickpockets?|smugglers?|vaults?", 0.45,
              {"template": "trip-hop", "band": "trio", "bpm": 104, "mood": ["dark", "energetic"], "key": "G dorian", "chords": "vamp", "groove": "funk", "purpose": "listen"}),
    "lounge": (r"casinos?|bars?|lounges?|cocktails?|elevators?|hotels?|restaurants?|diners?|las vegas|poker|gambl\w+|dinners?|banquets?|champagne|tea", 0.4,
               {"template": "trip-hop", "band": "trio", "bpm": 112, "mood": ["warm", "nostalgic"], "key": "F major", "chords": "long", "groove": "backbeat"}),
    "spy": (r"spy|spies|espionage|noir|detectives?|undercover|secret agents?|snipers?|interrogat\w+|investigat\w+|murder(?:s|er|ers)?|crimes?|criminals?|mafia|mobsters?|assassins?|suspects?|clues?", 0.35,
            {"template": "trip-hop", "band": "trio", "bpm": 76, "mood": ["dark", "tense"], "key": "D minor", "chords": "descent", "groove": "half-time"}),
    "stealth": (r"stealth(?:y|ily)?|sneak(?:s|ing|y)?|hiding|hide and seek|infiltrat\w+|secret bases?|ninjas?|lurk(?:s|ing)?|prowl(?:s|ing)?|break(?:ing)?[ -]in", 0.4,
                {"template": "trip-hop", "band": "electric", "bpm": 80, "mood": ["tense", "dark"], "key": "D minor", "chords": "vamp"}),
    "horror": (r"horror|monsters?|terror|haunt(?:ed|ing|s)?|zombies?|undead|nightmares?|creepy|ghosts?|ghostly|phantoms?|vampires?|werewol(?:f|ves)|witch(?:es)?|asylums?|graveyards?|cemeter(?:y|ies)|crypts?|tombs?|"
               r"halloween|cursed?|possess(?:ed|ion)|exorcis[tm]s?|spiders?|creatures?|skeletons?|slashers?|serial killers?|insane|insanity|madness|dread|swamps?|bogs?|morgues?|corpses?", 0.3,
               {"template": "ambient", "band": "drift", "bpm": 54, "mood": ["unsettling", "cold"], "key": "D phrygian", "chords": "drone"}),
    "exploring": (r"explor(?:e|es|ing|ation|er|ers)|adventur(?:e|es|er|ers|ing)|quests?|travel(?:s|ing|ling|ers?)?|wander(?:s|ing|er)?|open world|overworld|journeys?|voyages?|expeditions?|discover(?:y|ies|ing)?|treasures?", 0.3,
                  {"template": "ambient", "mood": ["dreamy", "hopeful"], "bpm": 66}),
    "love": (r"love|lovers?|romance|weddings?|brides?|kiss(?:es)?|dating|dates?|couples?|valentines?|anniversar(?:y|ies)|proposal|sunsets?|heart-to-heart|reunions?|reunited", 0.3,
             {"template": "ambient", "band": "chamber", "bpm": 68, "mood": ["warm", "hopeful"], "key": "F major", "chords": "romantic", "purpose": "listen"}),
    "ending": (r"credits|ending|epilogues?|finales?|the end|after the war|peace|hope|healing|recover(?:y|ing)|new beginnings?|graduation", 0.3,
               {"template": "ambient", "band": "chamber", "bpm": 76, "mood": ["hopeful", "nostalgic"], "key": "G major", "chords": "long", "purpose": "listen", "shape": "journey"}),
    "loss": (r"loss|losing|lost|death|dying|dead|died|dies|funerals?|goodbye|farewell|grief|mourning|gone|burn(?:ed|t)(?: down)?|destroyed|ruins|widow(?:er)?|graves?|defeat(?:ed|s)?|game over|fail(?:s|ed|ure)?|"
             r"heart-?break\w*|tragedy|tragic|regrets?|sacrifices?|alone|loneliness|breakups?|orphans?|homesick", 0.2,
             {"template": "ambient", "band": "chamber", "bpm": 58, "mood": ["melancholic"], "key": "D minor"}),
    "rite": (r"pagans?|slavic|norse|vikings?|tribal(?! drums)|tribes?|shamans?|rituals?|rites?|druids?|heathens?|stone circles?|bagpipes?|lyres?|cults?|ceremon(?:y|ies|ial)|summon(?:s|ing)?|drum circles?|bonfires?|totems?", 0.45,
             {"template": "folk", "band": "folk", "guitar": "lyre", "bpm": 96, "mood": ["dark", "nostalgic"], "key": "D dorian", "purpose": "listen"}),
    "tavern": (r"taverns?|inns?|pubs?|saloons?|village (?:fairs?|feasts?|fest\w*)|feasts?|barn dances?|hoedowns?|minstrels?|bards?", 0.55,
               {"template": "folk", "band": "folk", "guitar": "strum", "mood": ["warm", "energetic"], "key": "G major", "purpose": "dance"}),
    "frontier": (r"western|wild west|old west|frontiers?|cowboys?|outlaws?|gunslingers?|deserts?|prairies?|canyons?|ranch(?:es)?|sheriffs?|bandits?|horse(?:s|back|men)?|nomads?|mongol\w*|steppes?", 0.35,
                 {"template": "folk", "band": "folk", "guitar": "wide", "bpm": 84, "mood": ["nostalgic", "tense"], "key": "A minor", "purpose": "listen"}),
    "road": (r"road ?trips?|roads?|highways?|motorcycles?|bikers?|truck(?:s|ers?)?(?: stops?)?|car rides?|freeways?", 0.5,
             {"template": "folk", "band": "folk", "guitar": "rock", "bpm": 108, "mood": ["warm", "nostalgic"], "key": "A mixolydian", "purpose": "listen"}),
    "rest": (r"camp(?:s|ing|fires?)?|home|houses?(?! (?:music|beats?|tracks?))|villages?|villagers?|towns?|safe room|resting|farm(?:s|ing|ers?)?|cozy|garden(?:s|ing|ers?)?|cottages?|cabins?|grand(?:mother|father|ma|pa|parents)|fireplaces?|by the fire(?:side)?|hometown", 0.2,
             {"template": "folk", "band": "folk", "guitar": "pick", "bpm": 72, "mood": ["warm", "nostalgic"], "key": "C major"}),
    "daily": (r"shops?|shopping|shopkeepers?|merchants?|markets?|stores?|crafting|inventory|fishing|cooking|kitchens?|bak(?:ery|ing)|chefs?|schools?|classrooms?|slice of life|visual novels?|city builders?|"
              r"building|simulat(?:ion|or)|tycoon|pets?|puppy|puppies|cats?|kittens?|dogs?|everyday|routine|picnics?|minigames?|tutorials?", 0.4,
              _folk("roll", "G major", 96, keys=["Nylon guitar"], lead=["Marimba", "Vibraphone"], perc=["Shaker, Small"]) | {"mood": ["warm", "hopeful"], "purpose": "background"}),
    "puzzle": (r"puzzles?|riddles?|myster(?:y|ies|ious)|secrets?|strateg(?:y|ic)|tactics?|tactical|chess|thinking|clever|logic|brain ?teasers?|mazes?|labyrinths?", 0.25,
               {"template": "ambient", "band": "drift", "bpm": 68, "mood": ["dreamy", "tense"], "key": "D dorian", "chords": "vamp", "purpose": "background"}),
    "focus": (r"stud(?:y|ying)|focus(?:ing)?|homework|concentrat\w+|coffee ?(?:shops?|house)|coffee|chill(?:ed|ing|out)?|relax(?:ed|ing|ation)?|vibes?|podcasts?|vlogs?|stream(?:s|ing|ers?)?|office|waiting rooms?|librar(?:y|ies)|museums?|airports?|galler(?:y|ies)|exams?|reading", 0.2,
              {"template": "trip-hop", "band": "electric", "bpm": 76, "mood": ["warm", "dreamy"], "purpose": "background"}),
    "report": (r"news|broadcasts?|documentar(?:y|ies)|presentations?|corporate|explainers?|interviews?|adverts?|advertisements?|commercials?|ads?|science|scientific|time-?lapses?|technology|startup", 0.35,
               {"template": "ambient", "band": "layered", "bpm": 92, "mood": ["hopeful", "cold"], "key": "D major", "chords": "long", "purpose": "background"}),
    "sleep": (r"sleep(?:s|ing|y)?|bedtime|meditat(?:e|es|ing|ion)|yoga|spas?|massages?|breath(?:e|ing)|mindful(?:ness)?|zen|stargazing|asmr", 0.1,
              {"template": "ambient", "band": "drift", "bpm": 50, "mood": ["serene", "warm"], "key": "F lydian", "chords": "pedal", "purpose": "background", "drums": False}),
    "dream": (r"dream sequences?|dreams?|dreaming|trippy|psychedelic|hallucinat\w+|drunk(?:en)?|flashbacks?|memor(?:y|ies)|remember(?:s|ing)?|surreal|hypnotic", 0.2,
              {"template": "ambient", "band": "drift", "bpm": 60, "mood": ["dreamy", "nostalgic"], "key": "E lydian", "chords": "vamp", "drums": False}),
    "menu": (r"main menu|title screens?|menus?|loading screens?|lobby|lobbies|character select\w*", 0.2, {"template": "ambient", "mood": ["dreamy"], "purpose": "background"})}
TALK = r"talk(?:s|ing)?(?: to| with)?|dialog(?:ue)?s?|conversations?|speak(?:s|ing)?(?: to| with)?|chat(?:s|ting)?(?: to| with)?|briefings?|cutscenes?|narrat(?:or|ion)|voice-?overs?"

# Where or when it happens. The place colors every piece, and never starts one of its own. `players` are the people who live there: they play
# the whole piece when nothing louder happens, and in a big scene their drum and strings join the orchestra. `alone`: only where no scene is named.
PLACES: dict[str, tuple[str, Wishes]] = {
    "space": (r"(?:outer )?space ?ships?|(?:outer |deep )?space|galactic|galax(?:y|ies)|stars?|starships?|planets?|moons?|sci-?fi|cosmic|cosmos|astronauts?|asteroids?|orbit(?:al|s|ing)?|nebulas?|aliens?|ufos?|solar",
              {"mood": ["cold"]}),
    "city": (r"cit(?:y|ies)|streets?|urban|downtown|new york|skyscrapers?|rooftops?|subways?|alleys?|metropolis", {"mood": ["gritty"], "template": "synthwave"}),
    "neon": (r"neon(?: cit(?:y|ies)| streets?)?|cyber ?punk|dystopian?|dystopia|megacit(?:y|ies)|hackers?|hack(?:s|ing)?|androids?|futuristic|future|artificial intelligence|cyborgs?|holograms?", {"mood": ["cold"], "template": "cyberpunk"}),
    "machines": (r"robots?|robotic|factor(?:y|ies)|mechs?|laborator(?:y|ies)|labs?|computers?|drones?|machin(?:e|es|ery)|power plants?|submarines?|helicopters?|tanks?", {"mood": ["cold"], "template": "synthwave", "alone": True,
                 "players": {"template": "synthwave", "band": "machines", "bpm": 104, "key": "D minor", "chords": "vamp", "mood": ["cold", "gritty"]}}),
    "clockwork": (r"clockworks?|steam ?punk|clocks?|gears?|cogs?|tinkerers?|inventors?|workshops?|contraptions?", {"mood": ["cold"],
                  "players": _folk("roll", "A minor", 112, keys=["Harpsichord"], lead=["Xylophone"], perc=["Woodblock"], kick=["Bass Drum 3"])}),
    "past": (r"medieval|middle ages|castles?|kingdoms?|ancient|fantasy|dragons?|knights?|swords?|taverns?|vikings?|mytholog\w+|mythical|rpgs?", {"mood": ["nostalgic"], "real": True}),
    "stronghold": (r"fortress(?:es)?|strongholds?|citadels?|sieges?|besieged|dungeons?|warlords?|wizards?|sorcer(?:er|ers|y)|elves|elven|orcs?|dwarves|dwarven|dwarfs?|goblins?|trolls?|giants?|warriors?", {"mood": [], "real": True}),
    "empire": (r"rome|roman|romans|gree(?:k|ks|ce)|colosseum|olympus|spartans?|sparta|empires?|emperors?|civili[sz]ations?|gods?|godd?ess(?:es)?|titans?", {"mood": ["bright"], "real": True, "alone": True,
               "players": {"template": "synthwave", "band": "orchestra", "bpm": 84, "key": "D dorian", "chords": "pedal", "sounds": {"cast": {"keys": ["Folk harp"], "perc": ["Frame Drum"]}}}}),
    "court": (r"baroque|palaces?|royal(?:ty)?|royal court|courts?|ball ?rooms?|renaissance|kings?|queens?|princes?|princess(?:es)?|thrones?|aristocra\w+|nobles?|nobility|victorian|mansions?|manors?|duchess|duke", {"mood": [],
              "players": _folk("roll", "D major", 100, keys=["Harpsichord"], lead=["Violins, plucked", "Folk harp"], perc=["Tambourine"]) | {"drums": False}}),
    "east": (r"japan(?:ese)?|china|chinese|samurais?|ninjas?|shoguns?|korean?|vietnam(?:ese)?|bamboo|dojos?|east asian?|asian?|pagodas?|cherry blossoms?|ronin|tokyo|kyoto", {"mood": ["serene"],
             "players": _folk("wide", "D minor", 74, keys=["Dan tranh"], lead=["Folk harp"], kick=["Bass Drum 3"], perc=["Woodblock"])}),
    "dunes": (r"arab(?:ia|ian|ic)?|egypt(?:ian)?|pyramids?|pharaohs?|persian?|sultans?|bazaars?|caravans?|oas[ie]s|sphinx|mumm(?:y|ies)|middle east(?:ern)?|dunes?|bedouins?|genies?|morocc(?:o|an)|ottoman|scarabs?|camels?", {"mood": ["dark"],
              "players": _folk("roll", "D phrygian", 92, keys=["Folk harp"], lead=["Hungarian zither"], kick=["Frame Drum"], perc=["Darbuka"])}),
    "jungle": (r"jungles?(?! drum| beat| break| techno| tune| dnb)|rain ?forests?|aztecs?|mayan?s?|incas?|safaris?|savann?ah?s?|african?|primal|primitive|dinosaurs?|prehistoric|cave ?m[ae]n|stone age|elephants?|lions?|monkeys?|gorillas?", {"mood": ["energetic"],
               "players": _folk("roll", "D dorian", 108, keys=["Marimba"], lead=["Kalimba, Tanzania", "Balafon"], kick=["Frame Drum"], perc=["Conga", "Slit Drum", "Bobobo drums"])}),
    "island": (r"islands?|tropical|tropics|beach(?:es)?|hawaii(?:an)?|caribbean|luaus?|palm trees?|summer|summertime|vacations?|resorts?|surf(?:ing|ers?)?|poolside|coconuts?|lagoons?", {"mood": ["warm"],
               "players": _folk("strum", "C major", 104, "4/4", keys=["Nylon guitar"], lead=["Marimba"], perc=["Shaker, Small"], kick=["Cajon 1"])}),
    "latin": (r"mexic\w+|spain|spanish|flamenco|cuban?|salsa|latin|brazil(?:ian)?|bossa(?: nova)?|samba|rumba|tango|argentin\w+|mariachi|matadors?|fiestas?", {"mood": ["warm"],
              "players": _folk("strum", "A minor", 112, "4/4", keys=["Nylon guitar"], lead=["Vibraphone"], perc=["Claves", "Bongos", "Cabasa"], kick=["Cajon 2"])}),
    "circus": (r"circus(?:es)?|carnivals?|clowns?|fair ?grounds?|fun ?fairs?|amusement parks?|theme parks?|carousels?|merry-go-rounds?|ring ?masters?|jesters?|puppet(?:s|eers?)?|jugglers?|acrobats?|roller ?coasters?", {"mood": ["energetic"],
               "players": _folk("oompah", "C major", 168, "3/4", keys=["Transistor organ"], lead=["Xylophone"], kick=["Bass Drum 3"], perc=["Tambourine 1"])}),
    "toybox": (r"music box(?:es)?|lullab(?:y|ies)|nurser(?:y|ies)|bab(?:y|ies)|cradles?|childhood|dolls?|teddy bears?|toys?|snow ?globes?|ballerinas?", {"mood": ["serene"],
               "players": _folk("pick", "C major", 96, "3/4", keys=["Glockenspiel"], lead=["Hand chimes"]) | {"drums": False}}),
    "cartoon": (r"cartoons?|comics?|silly|goofy|funny|comed(?:y|ies|ic)|quirky|whimsical|cute|kids?|child(?:ren)?|playground|platformers?|cand(?:y|ies)|lollipops?|frogs?|bees?|bugs?|insects?|ants?|chickens?|ducks?|mushrooms?|bubbl(?:y|es)|slimes?|bouncy|mischie(?:f|vous)|pranks?|bumbling|clumsy|animated|toddlers?", {"mood": ["bright"],
                "players": _folk("oompah", "G major", 116, "4/4", keys=["Marimba"], lead=["Xylophone"], perc=["Woodblock"], kick=["Bass Drum 3"])}),
    "yuletide": (r"christmas|xmas|santa(?: claus)?|sleighs?|reindeers?|snow ?m[ae]n|yule(?:tide)?|gingerbread|mistletoe|north pole", {"mood": ["warm"],
                 "players": _folk("roll", "G major", 112, keys=["Hand chimes"], lead=["Glockenspiel"], perc=["Tambourine"]) | {"mood": ["warm", "bright"]}}),
    "church": (r"church(?:es)?|cathedrals?|choirs?|choral|monks?|monaster(?:y|ies)|hymns?|pray(?:er|ers|ing|s)?|priests?|heaven(?:ly|s)?|angel(?:s|ic)?|chapels?|holy|sacred|divine|temples?|chants?|chanting|shrines?|nuns?|saints?|cathedral organ|afterlife", {"mood": ["serene"],
               "players": {"template": "ambient", "band": "drift", "bpm": 60, "key": "D dorian", "chords": "long", "drums": False,
                           "sounds": {"cast": {"pad": ["Renaissance organ", "Synth choir", "Organ, quiet"], "keys": ["Tubular bells, church-like"], "lead": ["Concert harp"], "bass": ["Double bass, bowed"], "texture": ["Violins"]}}}}),
    "pirates": (r"pirates?|buccaneers?|(?:sea )?shant(?:y|ies)|sailors?|corsairs?|privateers?", {"mood": ["energetic"],
                "players": _folk("strum", "D dorian", 160, "6/8", keys=["Button accordion"], lead=["Guitar banjo"], kick=["Bass Drum 3"], perc=["Tambourine 1"])}),
    "cafe": (r"paris(?:ian)?|french|france|caf[eé]s?|bistros?|ital(?:y|ian)|venice|venetian|gondolas?|europe(?:an)?", {"mood": ["nostalgic"],
             "players": _folk("oompah", "A minor", 138, "3/4", keys=["Button accordion"], lead=["Nylon guitar"]) | {"drums": False}}),
    "steppe": (r"russian?|cossacks?|soviet|balkans?|ukrain\w+|poland|polish|siberian?", {"mood": ["melancholic"],
               "players": _folk("oompah", "D minor", 104, "4/4", keys=["Button accordion"], lead=["Hungarian zither"], kick=["Frame Drum"], perc=["Tambourine 1"])}),
    "highlands": (r"celtic|celts?|irish|ireland|scottish|scotland|highlands?|highlanders?|leprechauns?|moors?|cliffs?", {"mood": ["nostalgic"],
                  "players": _folk("roll", "D dorian", 144, "6/8", keys=["Folk harp"], lead=["Archtop guitar"], kick=["Frame Drum"], perc=["Tambourine 1"])}),
    "fairyland": (r"fair(?:y|ies)(?: tales?)?|enchant(?:ed|ing|ment)?|unicorns?|magic(?:al|ally)?|pixies?|sprites?|spells?|potions?|mermaids?|wonderlands?|storybooks?|rainbows?", {"mood": ["dreamy"],
                  "players": _folk("roll", "D lydian", 88, keys=["Concert harp"], lead=["Hand chimes", "Glockenspiel"], pad=["Violins", "Violas"]) | {"drums": False}}),
    "nature": (r"forests?|woods?|woodlands?|meadows?|rivers?|streams|creeks?|lakes?|ponds?|mountains?|alps|hills?|valleys?|sunrises?|dawn|mornings?|spring|springtime|autumn|leaves|birds?|wildlife|nature|flowers?|blossoms?|waterfalls?|animals?|"
               r"wolf|wolves|deer|foxes|fox|countryside|fields?|trees?|butterfl(?:y|ies)|breezes?|parks?", {"mood": ["serene"], "alone": True,
               "players": _folk("pick", "G major", 76, keys=["Folk harp"], lead=["Kalimba, Tanzania", "Nylon guitar"])}),
    "depths": (r"caves?|caverns?|mines?|mining|crystals?|underground|abyss|tunnels?|sewers?|grottos?|echoing", {"mood": ["cold"], "alone": True,
               "players": {"template": "ambient", "band": "drift", "bpm": 60, "key": "E minor", "chords": "vamp", "mood": ["dark", "cold"], "sounds": {"cast": {"keys": ["Vibraphone", "Kalimba, Kenya"]}}}}),
    "hell": (r"hell|hellish|infernos?|infernal|demons?|demonic|devils?|satan(?:ic)?|underworld|hellfire|berserk(?:er|ers)?", {"mood": ["aggressive"], "loud": True,
             "players": {"template": "folk", "band": "folk", "guitar": "metal", "bpm": 92, "key": "D phrygian", "mood": ["dark", "aggressive"]}}),
    "lava": (r"lavas?|volcano(?:es)?|volcanic|magma|molten|(?<!by the )fire|flames?|flaming|eruptions?", {"mood": ["aggressive"], "real": True,
             "players": {"template": "synthwave", "band": "orchestra", "bpm": 112, "key": "C minor", "chords": "pedal", "mood": ["tense", "aggressive"], "sounds": {"cast": {"perc": ["Anvil", "Bobobo drums"], "kick": ["Bass Drum 3"]}}}}),
    "wasteland": (r"post[ -]?apocalyp\w+|apocalypse|apocalyptic|wastelands?|bunkers?|fallout|nuclear|barren|radiation|survivors?|survival|ghost towns?|rust(?:y|ed)?", {"mood": ["cold"], "alone": True,
                  "players": _folk("wide", "E minor", 72, keys=["Archtop guitar"], perc=["Brake drum", "Shaker, Large"]) | {"mood": ["melancholic", "cold"]}}),
    "snow": (r"snow(?:y|ed|ing|storms?|fall)?|winter|wintry|arctic|antarctic|tundra|glaciers?|blizzards?|frost(?:y|ed|bitten)?|ice|igloos?", {"mood": ["cold"], "alone": True,
             "players": _folk("pick", "E minor", 72, keys=["Hand chimes"], lead=["Folk harp"], pad=["Violins", "Violas"]) | {"mood": ["cold", "serene"]}}),
    "sea": (r"seas?|oceans?|underwater|pirates?|sail(?:s|ing)?|rain(?:y|ing|s)?|boats?|harbou?rs?|lighthouses?|diving|divers?|coral|fish(?:es)?|whales?|dolphins?|waves?|mist(?:y)?|fog(?:gy)?|clouds?", {"mood": ["dreamy"]})}
COLORS_ONLY = ("spy", "horror")  # kinds of story: next to something that happens, they give it their color
DRIVEN = ("battle", "chase", "countdown", "storm", "stealth", "spy", "horror")  # scenes that a machine can drive
CALM = ("menu", "exploring")  # scenes whose style may follow the place
WILD = r"jungles?|tribal|tribes?|shamans?|barbarians?|pagans?|primal|primitive|savages?|cannibals?|prehistoric|cave ?m[ae]n|stone age|dinosaurs?|gorillas?|war ?drums"  # a fight there is low and rough
KEEPS = ("tavern", "rite", "march", "sport")  # these bring their own players, wherever they are

# Styles that are asked for by name. They win over what the scene would have chosen.
STYLES: dict[str, tuple[str, Wishes]] = {
    "ragtime": (r"ragtime|honky[ -]?tonk|(?:saloon|player|barroom) piano|silent (?:film|movie)", _folk("oompah", "C major", 108, "4/4", keys=["Player piano, old"], lead=["Player piano, old"]) | {"drums": False}),
    "jazz": (r"jazz(?:y)?|be-?bop|swing(?:ing)?|big band|smooth jazz", {"template": "trip-hop", "band": "trio"}),
    "gospel": (r"gospel", {"template": "trip-hop", "band": "trio", "bpm": 84, "chords": "long", "key": "F major", "sounds": {"cast": {"pad": ["Transistor organ", "Synth choir"]}}}),
    "jungle": (r"jungle (?:beats?|breaks?|breakbeats?|techno|tune|dnb|drums? (?:and|n|'n'|&) bass)|(?:oldschool|old[ -]school|ragga|(?:19)?90'?s|nineties) jungle|breakcore", {"template": "synthwave", "band": "machines", "groove": "jungle", "bpm": 162, "mood": ["energetic"]}),
    "drum-and-bass": (r"drum (?:and|n|'n'|&) bass|dnb", {"template": "synthwave", "band": "machines", "groove": "drum-and-bass", "bpm": 170}),
    "trip-hop-beat": (r"trip[ -]?hop (?:beats?|drums?|grooves?)|dusty (?:trip|hip)[ -]?hop", {"template": "trip-hop", "band": "electric", "groove": "dusty", "bpm": 82}),
    "breakbeat": (r"break ?beats?|breaks(?= (?:music|tracks?|songs?|tune))", {"template": "trip-hop", "band": "electric", "groove": "breakbeat", "bpm": 125, "mood": ["energetic"]}),
    "big-beat": (r"big[ -]?beats?", {"template": "trip-hop", "band": "electric", "groove": "big-beat", "bpm": 115, "mood": ["energetic", "gritty"], "chords": "vamp"}),
    "dubstep": (r"dub ?step|trap(?: drums?)?(?= (?:music|beats?|songs?))", {"template": "synthwave", "band": "machines", "groove": "half-time", "bpm": 140, "mood": ["aggressive"]}),
    "club": (r"techno|(?:deep |acid )?house(?= (?:music|beats?|tracks?))|edm|trance|raves?|(?:night)?clubs?(?= (?:music|scene|beats?|tracks?))|night ?clubs?|dance ?floors?|djs?|fashion shows?|runways?|electronica",
             {"template": "synthwave", "band": "machines", "groove": "four", "bpm": 126, "purpose": "dance"}),
    "disco": (r"disco|nu[ -]disco|boogie", {"template": "synthwave", "band": "electric", "groove": "four", "bpm": 116, "purpose": "dance"}),
    "hip-hop": (r"(?:lo-?fi )?hip[ -]?hop|rap(?:pers?|ping)?|freestyle|graffiti", {"template": "trip-hop", "band": "electric", "groove": "boom-bap", "bpm": 90}),
    "soul": (r"soul(?= (?:music|songs?|tracks?|band))|r&b|rnb|neo[ -]soul", {"template": "trip-hop", "band": "electric", "groove": "half-time", "bpm": 76, "mood": ["warm"]}),
    "arcade": (r"chip ?tunes?|(?:8|16|eight|sixteen)[ -]?bit|(?:retro )?arcades?|pixel(?: art|ated)?", {"template": "synthwave", "band": "machines", "bpm": 140, "density": 0.7, "sounds": {"recorded": "none"}}),
    "punk": (r"punk(?:[ -]rock)?|skate punk", {"template": "folk", "band": "folk", "guitar": "rock", "bpm": 164, "mood": ["energetic", "gritty"]}),
    "classical": (r"classical|sonatas?|elegant|refined|sophisticated|ballet", {"template": "ambient", "band": "chamber", "chords": "romantic"}),
    "opera": (r"operas?|operatic|overtures?", {"template": "synthwave", "band": "orchestra", "chords": "romantic", "sounds": {"cast": {"texture": ["Violins, tremolo"]}}}),
    "polka": (r"polkas?|oom-?pah", _folk("oompah", "G major", 124, "4/4", keys=["Button accordion"], lead=["Guitar banjo"])),
    "waltz": (r"walt(?:z|zes|zing)|three[ -]four", {"meter": "3/4", "bpm": 150}),
    "epic": (r"epic|cinematic|(?:movie )?trailers?|blockbuster|monumental|colossal", {"template": "synthwave", "band": "orchestra", "shape": "build"})}

# Instruments by name. The oboe, recorder and harmonica are not here, because their recordings speak too late for a tune. The part they take, who is meant, and for what only hands or mallets can play, the way it is played when nothing else says so.
INSTRUMENTS: dict[str, tuple[str, list[str], str]] = {
    r"harpsichords?": ("keys", ["Harpsichord"], "roll"), r"(?:concert |celtic |folk )?harps?": ("keys", ["Concert harp", "Folk harp"], "roll"),
    r"marimbas?": ("keys", ["Marimba"], "roll"), r"xylophones?": ("keys", ["Xylophone"], "roll"), r"vibraphones?": ("keys", ["Vibraphone"], "roll"),
    r"glockenspiels?|celestas?": ("keys", ["Glockenspiel"], "roll"), r"(?:hand ?)?chimes": ("keys", ["Hand chimes"], "roll"), r"kalimbas?|thumb pianos?|mbiras?": ("keys", ["Kalimba, Tanzania"], "roll"),
    r"balafons?": ("keys", ["Balafon"], "roll"), r"zithers?": ("keys", ["Hungarian zither"], "roll"), r"dan tranh": ("keys", ["Dan tranh"], "roll"), r"(?:button )?accordions?|concertinas?": ("keys", ["Button accordion"], "oompah"),
    r"(?:clavinets?|clavs?)": ("keys", ["FM clavinet"], ""), r"(?:electric|hammond|transistor) organs?|organist": ("keys", ["Transistor organ"], ""),
    r"(?:pipe |church )?organs?": ("pad", ["Renaissance organ", "Organ, quiet"], ""), r"choirs?|choral": ("pad", ["Synth choir", "Voice, ah"], ""),
    r"brass|(?:french )?horns?|trombones?": ("pad", ["French horn", "Trombone"], ""), r"(?:war|tribal|hand|jungle|pounding) drums": ("perc", ["Bobobo drums", "Conga"], ""),
    r"banjos?": ("lead", ["Guitar banjo"], ""), r"(?:tenor )?sax(?:ophones?)?": ("lead", ["Tenor sax"], ""), r"soprano sax": ("lead", ["Soprano sax"], ""),
    r"flutes?": ("lead", ["Flute"], ""), r"ocarinas?": ("lead", ["Ocarina"], ""), r"clarinets?": ("lead", ["Clarinet"], ""),
    r"trumpets?": ("lead", ["Trumpet, muted"], ""), r"violins?|fiddles?": ("lead", ["Violin"], ""), r"cellos?|strings": ("pad", ["Cellos", "Violas", "Violins"], ""),
    r"(?:upright|double|stand-?up) bass": ("bass", ["Double bass, plucked"], ""), r"bongos?": ("perc", ["Bongos"], ""), r"congas?": ("perc", ["Conga"], ""), r"darbukas?|doumbeks?": ("perc", ["Darbuka"], ""),
    r"tambourines?": ("perc", ["Tambourine"], ""), r"shakers?|maracas?": ("perc", ["Shaker, Small"], ""), r"cowbells?": ("perc", ["Cowbells"], ""), r"woodblocks?": ("perc", ["Woodblock"], ""), r"claves": ("perc", ["Claves"], ""),
    r"anvils?": ("perc", ["Anvil"], ""), r"(?:hand ?)?claps?|clapping": ("snare", ["Claps"], "")}

# More ways to say a mood that brief.MOODS knows. They are read in requests only, and not in what the makers of a sound wrote about it.
FEELINGS = {
    "melancholic": r"depress\w+|tearful|tears|crying|cry|somber|sadness|sorrow|hopeless|broken|hurt|pain(?:ful)?|longing|missing|abandoned|deserted|forgotten", "nostalgic": r"old[ -]?(?:timey|school|fashioned)|timeless|antique|rustic|homey",
    "hopeful": r"happy|happier|happiness|joy|joyous|merry|festive|jolly|proud|brave|glorious|grand|encouraging|motivat\w+|positive|innocent|born|birth|magnificent|regal", "serene": r"light(?!-)|airy|soft|softly|easy(?:going)?|laid[ -]?back|mellow|still|stillness|silent|silence|quietly|floaty|minimalist|safe|evenings?",
    "unsettling": r"strange|weird|odd|disturb\w+|scared|fear|fearful|frighten\w+|twisted|unnatural|unknown|psychological|insidious|scarier|wrong|invisible", "tense": r"pressure|stress\w*|danger|worried|worry|thrill\w*|nervy|edge of your seat|on edge|desperate|desperation|risky|suspicious|drama(?:tic)?|hunt(?:s|ed|ing|ers?)?|trapped|unease|stormy|mobs?|gangs?|enem(?:y|ies)|rivals?|rivalry",
    "dark": r"heavy|midnight|shadow\w*|black|grim|bleak|darkness|darker|deadly|doom(?:ed)?|moody|grave|nights?|nighttime|prisons?|prisoners?|jails?|lairs?|wicked", "warm": r"smooth|sweet|sweetly|friendly|friends|friendship|family|lovely|cuddly|comfy|homely|kind-hearted|sensual|sexy",
    "bright": r"colou?rful|shiny|sparkl\w+|light-?hearted|fresh|sunlight|sunshine|sun|glitter\w*|shimmering|breezy", "cold": r"empty|emptiness|distant|vast|bitter|hollow|metallic|robotic|digital|glitchy|hospitals?|clinics?|sterile",
    "gritty": r"grimy|rough|dusty|sleazy|smoky|edgy|filthy|crunchy|distorted|muddy|sweaty|warehouses?|junkyards?", "dreamy": r"beautiful|pretty|fantastical|spacey|wonder|bliss\w*|gorgeous|elegiac|misty-eyed|timeless|graceful|spiritual|moonli(?:t|ght)|glow(?:s|ing)?|sky|skies|twilight|dusk",
    "energetic": r"excit\w+|hype|fast-paced|high[ -](?:energy|speed)|pumping|pumped|intense|intensity|powerful|power|frantic|frenetic|crazy|chaos|chaotic|wild|catchy|hectic|speedy|loud|quick|dynamic|bold|crowds?|crowded",
    "aggressive": r"rage|raging|violen\w+|brutal|savage|fierce|hard|hardcore|badass|wrath|anger|mean|ruthless|destruction|vengeful|revenge|vengeance|bloody|merciless|ferocious"}

# Words around a wish that ask for nothing by themselves.
FRAME = set("""melody melodies cue modern corridor garage give great soundtrack soundtracks score video videos game games film films movie movies tv show series my our while when on where other others pilots pilot theme themes themed want wants need needs
please good amazing cool awesome nice perfect best better during you your i we am are is was were s they their them it's its this these those player players characters character people person man woman men women guy girl boy
then scene scenes moment moments write create compose generate produce called named there be been being by from into or ship ships between large big huge small little tiny own level levels fun something anything
through everyone comes come coming got get gets down down, up out over under around across near inside outside above below behind before after until final last first second next hero heroes heroine beats beat his her him she he
about who has have had can could should would will walks walk walking thinks think looks look looking songs tracks tune tunes piece pieces sound sounds sounding like kind sort type bit really quite so too more most much
lots lot full whole all every each just only one two three new old day days sequence part parts section segment episode chapter stage stages world area zone map place rooms room hall background-music bgm ost instrumental vibe
mood mission missions project app website youtube video's use used using play plays played playing goes go going gets starts start starting begins turns becomes appears arrives takes take meets sees finds finding him us if as than no yes maybe
slightly little strong high low against set theirs mini indie action activity center street-level crawler roguelike roguelite mmo fps novel genre inspired based trailer intro outro loopable loop minute minutes second seconds story stories car cars bank item items gadget gadgets tower towers station stations life solving solves rides riding ride book books window windows screen screens singing sings sim anime mount fashion train trains train's return returns returning waiting wait falling fall falls rising open opens opening closed close side set again many years year meet says said telling tells tell someone somebody crossing makes made mistake wakes awakens slowly right attic land channel gate gates serving stealing sinking climbing breaks breaking friend master soldier time evening's""".split())
