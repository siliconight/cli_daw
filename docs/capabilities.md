# What CLI DAW can do

For people, and for AI apps that are asked *"what is CLI DAW capable of?"* Everything on this page can be used in a plain sentence. The page is written by
`scripts/capabilities.py` from the program itself, and a test fails when it is out of date. `daw words` gives the same lists in a terminal, `daw words --json` as data. How to call the tools: [for-ai.md](for-ai.md).

## In short

- **Songs** from a sentence, 15 seconds to 6 minutes long, mixed and mastered, with stems. Places, periods and many scenes are played by real, recorded instruments.
- **Sound effects** in families of variations, from recordings and layers, placed in a room.
- **All audio of a game** in one folder that Godot 4 understands.
- **Changes in plain words**: "softer drums", "make it smokier". Only that changes, and every change can be undone.
- **File types**: wav, wav16, flac, mp3, ogg, stems, midi.
- Everything can be sold in games, films and videos, with no fee and no credit.

## Songs

### What happens

battle, chase, countdown, storm, victory, hero, reward, march, sport, flight, party, villain, heist, lounge, spy, stealth, horror, exploring, love, ending, loss, rite, tavern, frontier, road, rest, daily life, puzzle, focus, report, sleep, dream, menu.

### Where it happens

Many places bring players of their own. In a big scene, such as a battle, an orchestra plays and they join it. A fight in a jungle or between tribes gets low voices and a didgeridoo.

| Place | Some words for it | Who plays |
|---|---|---|
| space | space, galactic, galaxy, star, starship | follows the scene |
| city | city, street, urban, downtown, new york | follows the scene |
| neon city | dystopia, megacity, hacker, hack, android | follows the scene |
| machines | robot, robotic, factory, mech, laboratory | follows the scene |
| clockwork | clockwork, clock, gear, cog, tinkerer | Harpsichord, Xylophone, Bass Drum, Woodblock |
| Middle Ages | medieval, middle ages, castle, kingdom, ancient | follows the scene |
| stronghold | fortress, stronghold, citadel, siege, besieged | follows the scene |
| empire | rome, roman, romans, greek, colosseum | Folk harp, Frame Drum |
| court | baroque, palace, royal, royal court, court | Harpsichord, Violins (plucked), Folk harp, Tambourine |
| East Asia | japan, china, chinese, samurai, ninja | Dan tranh, Folk harp, Bass Drum, Woodblock |
| dunes | arab, egypt, pyramid, pharaoh, persia | Folk harp, Hungarian zither, Frame Drum, Darbuka |
| jungle | jungle, aztec, maya, inca, safari | Marimba, Kalimba (Tanzania), Balafon, Frame Drum, Conga, Slit Drum, Bobobo drums |
| island | island, tropical, tropics, beach, hawaii | Nylon guitar, Marimba, Cajon, Shaker (Small) |
| Latin | spain, spanish, flamenco, cuba, salsa | Nylon guitar, Vibraphone, Cajon, Claves, Bongos, Cabasa |
| circus | circus, carnival, clown, amusement park, theme park | Transistor organ, Xylophone, Bass Drum, Tambourine |
| toy box | music box, lullaby, nursery, baby, cradle | Glockenspiel, Hand chimes |
| cartoon | cartoon, comic, silly, goofy, funny | Marimba, Xylophone, Bass Drum, Woodblock |
| yuletide | christmas, xmas, santa, sleigh, reindeer | Hand chimes, Glockenspiel, Tambourine |
| church | church, cathedral, choir, choral, monk | Tubular bells (church-like), Concert harp, Renaissance organ, Synth choir, Organ (quiet), Double bass (bowed), Violins |
| pirates | pirate, buccaneer, shanty, sailor, corsair | Button accordion, Guitar banjo, Bass Drum, Tambourine |
| cafe | paris, french, france, bistro, italy | Button accordion, Nylon guitar |
| steppe and Eastern Europe | russia, cossack, soviet, balkan, poland | Button accordion, Hungarian zither, Frame Drum, Tambourine |
| highlands | celtic, celt, irish, ireland, scottish | Folk harp, Archtop guitar, Frame Drum, Tambourine |
| fairyland | fairy, enchant, unicorn, magic, pixie | Concert harp, Hand chimes, Glockenspiel, Violins, Violas |
| nature | forest, wood, woodland, meadow, river | Folk harp, Kalimba (Tanzania), Nylon guitar |
| depths | cave, cavern, mine, mining, crystal | Vibraphone, Kalimba (Kenya) |
| hell | hell, hellish, inferno, infernal, demon | follows the scene |
| lava | lava, volcano, volcanic, magma, molten | Bass Drum, Anvil, Bobobo drums |
| wasteland | apocalypse, apocalyptic, wasteland, bunker, fallout | Archtop guitar, Brake drum, Shaker (Large) |
| snow | snow, winter, wintry, arctic, antarctic | Hand chimes, Folk harp, Violins, Violas |
| sea | sea, ocean, underwater, pirate, sail | follows the scene |

### Styles

trip-hop, synthwave, cyberpunk, folk, ambient, ragtime, jazz, gospel, jungle, drum-and-bass, trip-hop-beat, breakbeat, big-beat, dubstep, club, disco, hip-hop, soul, arcade, punk, classical, opera, polka, waltz, epic, rock, heavy metal, funk, reggae, blues, jig.

### Periods

| Period | Some words for it | Who plays |
|---|---|---|
| antiquity | antiquity, classical antiquity, babylon, mesopotamia, bronze age | Medieval lyre, Frame Drum |
| tudor | tudor, elizabethan, jacobean, minstrelsy, madrigal | Folk harp, Violins (plucked), Tambourine |
| rococo | rococo, 1700s, powdered wig, minuet, galant | Harpsichord, Violins (plucked) |
| regency | regency, georgian era, 1800s, edwardian, gaslight | Piano and strings |
| 1920s | 1920s, twenties, jazz age, prohibition, flapper | Player piano (old), Clarinet, Double bass (plucked) |
| 1930s | 1930s, thirties, great depression, hobo, soup kitchen | Clarinet, Double bass (plucked) |
| 1940s | 1940s, forties, wartime, home front, blackout | Living room piano, Trumpet (muted), Double bass (plucked) |
| 1950s | 1950s, fifties, atomic age, doo wop, sock hop | Vibraphone, Double bass (plucked) |
| 1960s | 1960s, sixties, go go, flower power, hippie | Transistor organ, Flute (expressive), Tambourine |
| 1970s | 1970s, seventies, bell bottom, shag carpet, muscle car | FM clavinet, Conga |
| 1980s | 1980s, eighties, vhs era, shoulder pads, mall era | Synths and drum machines |
| 1990s | 1990s, nineties, dial up, slacker, gen x | Electric band |
| 2000s | 2000s, two thousands, noughties, millennium, flip phone | Synths and drum machines |
| 2010s | 2010s, twenty tens, modern day, contemporary, present day | Recordings and synths together |
| dieselpunk | industrial revolution, interwar, smokestack, foundry | Anvil, Brake drum |
| rayguns | rayguns, space age, raygun, ray gun | Vibraphone |

### Flavors

Words from other senses. Each does something definite to the notes, to the mix, and to sound effects. Up to 3 in one request, also in a change: "less rusty", "silkier melody".

| Flavor | Also | For an effect it means |
|---|---|---|
| sweet | sugary, syrupy, honey, caramel, candy | soft clean |
| rich | rich, melted, chocolate, creamy, buttery | soft warm thick |
| sour | sour, vinegary, acrid, curdled, rancid | sharp thin dirty |
| spicy | spicy, zesty, peppery, tangy, fiery | bright crunchy punchy |
| salty | salty, briny, sea salt, savory, umami | crunchy dry |
| minty | mint, menthol, eucalyptus, citrus, lemony | bright clean crisp |
| boozy | whisky, bourbon, boozy, drunken, tipsy | warm muffled |
| juicy | juicy, succulent, meaty, beefy | juicy fat |
| silky | silk, satin, sleek, glossy, polished | smooth soft clean |
| fuzzy | fuzz, furry, bristly, scratchy, prickly | distorted warm gritty |
| fluffy | fluffy, feather, cotton, woolly, pillowy | soft light warm |
| jagged | jagged, spiky, thorny, barbed, serrated | sharp harsh crunchy |
| sticky | sticky, gooey, slimy, oily, greasy | slimy thick |
| brittle | brittle, fragile, frail, paper thin, eggshell | thin light crackly |
| sturdy | sturdy, solid, rock solid, robust, burly | heavy huge deep |
| guttural | guttural, gravelly, throaty, growly, husky | deep distorted menacing |
| golden | golden, gilded, amber, honeyed light, sunlit | warm shiny |
| silver | silver, pearly, pearl, opalescent, iridescent | bright clean spacious |
| crimson | crimson, scarlet, blood red, burgundy, ruby | dark heavy |
| deep blue | deep blue, midnight blue, indigo, navy blue, cobalt | dark spacious |
| pastel | pastel, watercolor, peachy, rosy, pale | soft light clean |
| sepia | sepia, monochrome, black and white, greyscale, grayscale | muffled thin |
| vivid | vivid, technicolor, saturated, dazzling, flamboyant | bright juicy |
| smoky | smoky, sultry, bluesy, after hours, late night | warm muffled |
| misty | mist, fog, hazy, haze, cloudy | distant muffled spacious |
| scorched | scorched, burning, blazing, parched, sun baked | dry crackly harsh |
| humid | humid, muggy, balmy, sweltering, sticky heat | warm thick wet |
| frosty | frosty, glacial, chilly, chilling, crisp | bright crisp thin |
| stormy | tempestuous, blustery, windswept, turbulent, squally | heavy gritty spacious |
| glassy | glassy, glass like, porcelain, icicle, chandelier | bright clean sharp |
| wooden | wooden, woody, oaken, oak, cedar | warm dry |
| metallic | metallic, tinny, steely, chrome, brassy | sharp harsh |
| rusty | rusty, corroded, creaky, squeaky, weathered | dirty gritty crunchy |
| leathery | leather, suede, saddle worn, hide bound | warm dry thick |
| stony | stony, granite, marble, craggy, monolithic | heavy spacious |
| plastic | plastic, toy like, cheap, bubble gum, rubbery | thin bright dry |
| intimate | close up, up close, bedside, whisper, hushed | close dry soft |
| cavernous | cavernous, echoey, reverberant, cathedral like, spacious | echoing spacious |
| submerged | submerged, watery, liquid, aquatic, drowned | muffled dark wet |
| faraway | far away, far off, half remembered, ghostly, spectral | distant muffled echoing |
| swirling | swirling, spinning, whirling, spiral, dizzy | alive spacious |
| pulsing | pulsing, throbbing, heartbeat, hypnotic, trance like | alive punchy |
| bouncy | bouncy, springy, perky, peppy, zippy | light snappy |
| sluggish | sluggish, lumbering, plodding, trudging, lethargic | slow heavy |
| breakneck | breakneck, blistering pace, galloping, headlong, hurtling | fast sharp |
| floating | float, drifting, hovering, weightless, buoyant | light spacious long |
| luxurious | luxurious, opulent, lavish, expensive, upscale | smooth warm spacious |
| gothic | gothic, vampiric, vampire, macabre, funereal | dark echoing sinister |
| stoic | stoic, austere, spartan, aloof, solemn | calm dark |
| rugged | rugged, salt of the earth, down to earth, homespun, hand made | organic gritty |
| pristine | pristine, clean, spotless, crystal clear, immaculate | clean clear |
| worn tape | cassette, warbly, wobbly, washed out, faded photograph | muffled warm crackly |

### Moods

melancholic, nostalgic, hopeful, serene, unsettling, tense, dark, warm, bright, cold, gritty, dreamy, energetic, aggressive. Most of their synonyms are understood too.

### Instruments that can be asked for by name

Anvil, Balafon, Bobobo drums, Bongos, Button accordion, Cellos, Claps, Clarinet, Claves, Concert harp, Conga, Cowbells, Dan tranh, Darbuka, Double bass (plucked), FM clavinet, Flute, Folk harp, French horn, Glockenspiel, Guitar banjo, Hand chimes, Harpsichord, Hungarian zither, Kalimba (Tanzania), Marimba, Ocarina, Organ (quiet), Renaissance organ, Shaker (Small), Soprano sax, Synth choir, Tambourine, Tenor sax, Transistor organ, Trombone, Trumpet (muted), Vibraphone, Violas, Violin, Violins, Voice (ah), Woodblock, Xylophone. Also pianos (Rhodes, electric-piano, earthy-piano), acoustic and electric guitars, and sub bass.

### All recorded instruments in the library

All CC0. The composer picks from them by itself. Some play only where they suit, because they speak slowly or have few notes.

| Family | Instruments |
|---|---|
| brass | French horn, French horn (muted), Trombone, Trumpet (muted), Tuba |
| drums and percussion | Agogo bells, Anvil, Bass Drum, Bobobo drums, Bongos, Brake drum, Cabasa, Cajon, Claps, Claves, Conga, Cowbells, Darbuka, Frame Drum, Hi-Hat Cymbal, Rock hi-hat, Rock kick, Rock snare, Rock toms and cymbals, Shaker (Large), Shaker (Small), Slit Drum, Snare Drum (Modern), Snare Drum (Rope Tension), Synth drums (vintage), Tambourine, Timpani, Tom, Woodblock |
| keys | Button accordion, FM clavinet, FM piano, Harpsichord, Organ (quiet), Pipe organ (loud), Renaissance organ, Transistor organ |
| mallets | Balafon, Balafon (soft), Glockenspiel, Hand chimes, Marimba, Nepalese hand bells, Nyunga nyunga, Tubular bells, Tubular bells (bright), Tubular bells (church-like), Tubular glockenspiel, Vibraphone, Vibraphone (bowed), Wine glasses, Xylophone, Xylophone (medium) |
| pianos | Knight upright piano, Living room piano, Player piano (old), Upright piano, Yamaha upright piano |
| plucked | Archtop guitar, Concert harp, Dan tranh, Dan tranh (vibrato), Electric bass (flatwound), Electric bass (roundwound), Electric guitar (hollow body), Electric guitar (solid body), Folk harp, Guitar banjo, Harp, Hungarian zither, Kalimba (Kenya), Kalimba (Tanzania), Mbira, Medieval lyre, Nylon guitar, Steel guitar, Strumstick |
| strings | Cellos, Cellos (plucked), Cellos (short), Cellos (tremolo), Double bass (bowed), Double bass (plucked), Violas, Violas (plucked), Violin, Violins, Violins (plucked), Violins (short), Violins (tremolo) |
| voices | Synth choir, Voice (ah) |
| winds | Alto recorder, Bagpipe, Bagpipe drone, Bassoon, Clarinet, Didgeridoo, Flute, Flute (expressive), Harmonica, Oboe, Ocarina, Soprano sax, Tenor recorder, Tenor sax, Tenor sax (plain) |

### Synths and amplifiers

- **VCSE**, our own synth, with 82 sounds, and **OB-Xf** with 437 CC0 presets. They lead in synth styles, and in scenes without a place, such as a plain battle. Elsewhere they stay behind the real players.
- **Woodgrain** and **Iron Current**, our own guitar amplifiers.

## Sound effects

### Kinds

gunshot, sword, armor, bow, explosion, laser, footstep, door, cloth, voice, impact, shatter, rain, wind, thunder, stream, sea, drop, fire, engine, passing, city, ship, whoosh, riser, boom, click, confirm, error, pickup, spell, shield, creature, woods, foley, alarm.

### How to describe one

- **Made of or on**: metal, wood, stone, glass, gravel, snow, mud, grass, leather.
- **Place**: car, small room, bathroom, corridor, hall, cathedral, warehouse, cave, tunnel, field, forest, street, canyon.
- **Echo**: a slapback, a tape echo, an oil can echo, a reverse echo.
- **Size**: heavy, big, huge, large, massive, deep; or light, small, tiny, little, thin, weak.
- **Far**: distant, far, faraway, away, background, offscreen; or near, close, nearby, upfront.
- **Bright**: bright, crisp, sharp, clear, shiny; or dark, muffled, dull, dampened, warm, muted.
- **Wet**: echoing, echo, reverb, spacious, wet; or dry, tight.
- **Crunch**: crunchy, crispy, crackly, crackling; or smooth, clean.
- **Juice**: juicy, tasty, meaty, punchy, satisfying, beefy; or lean.
- **Squelch**: squishy, squelchy, slimy, gooey, bloody, gory.
- **Alive**: alive, lively, living, organic; or static, lifeless.
- **Dread**: scary, visceral, primal, terrifying, horrifying, horrific; or friendly, cute, funny, happy.
- **Rough**: aggressive, dirty, distorted, gritty, brutal, harsh; or soft, gentle, quiet, subtle, calm.
- **Long**: long, slow, lasting; or short, quick, fast, brief, snappy.

### Things that break, things in the hand, and what is wet

138 sounds with a layer for each job: contact, weight, texture, release and what is left. A recording leads where one fits. Ask for them in plain words.

- **Dry**: a bone that breaks; a body that falls to the ground; claws that tear into something; a blow with a shock in it; a zipper; a backpack or gear that is moved into place; a bunch of keys; a glass bottle that is picked up or set down; a plastic container that is handled; a thing that is put on a table; a metal thing that is dropped; a cardboard box that is crushed; stone, brick or concrete that breaks and falls; a giant insect; large wings; a robot that speaks without words; a heartbeat (loop); an elevator or a heavy platform that moves (loop); a bow that is drawn; a longbow that looses an arrow; a bow that is drawn, held and loosed; a crossbow that shoots; a crossbow that is wound and loaded; an arrow that is put on the string; an arrow that is pulled from a quiver; an arrow that flies past; many archers who loose together; arrows that come down all around; an arrow that hits wood; an arrow that hits a shield; an arrow that glances off armor; an arrow that sticks in the ground; a ballista that shoots; a catapult that throws; a knife or an axe that is thrown; a sling that is swung and lets go; a bullet that hits dirt; a bullet that hits concrete; a bullet that hits steel; a bullet that hits wood; a bullet that hits glass; a bullet that hits body armor; a bullet that hits a helmet; a heavy, blunt blow; a bullet that bounces away; a bullet that flies past; a shot through a silencer; a trigger on an empty weapon; a weapon that jams; a magazine that is released; a magazine that is taken out; a magazine that is pushed in; a magazine that falls to the ground; a pistol slide that is pulled and let go; a rifle bolt that is worked; a shotgun that is pumped; a shell that is pushed into a shotgun; a safety that is switched; a weapon that is picked up; a weapon that is put away; a cartridge case that falls to the floor; a weapon that is reloaded: magazine out, magazine in, slide; a burst of gas from a valve; a vent that blows out exhaust; gas that leaks from a pipe (loop); a hydraulic piston that moves and stops; pressure that evens out; a stun grenade; a smoke grenade; electrical equipment that explodes; a vehicle that explodes; a door that is blown or broken open; a wall that collapses; a heavy metal door that opens; a wooden door that is kicked; furniture that breaks; a chain-link fence that is hit; a metal trash can that is knocked over; electrical equipment that is damaged and shorts out; a vault that unlocks and opens; a player who lands hard; a player who slides over the ground; tactical gear that moves.
- **Wet and alive**: a bone that breaks inside a body; slime that slaps against something; a hand that squeezes something full of goo; sticky slime that is pulled apart; a wet seal that lets go; sticky goo that is peeled off a wall; a heavy blob that lands; jelly that wobbles; something soft and wet that is crushed; wet skin or flesh that tears; a monster that eats; a large creature that swallows; a wet mouth that opens; a wet mouth that shuts; a creature with a wet cough; a deep gurgle in a throat; a long tongue that shoots out and back; an alien egg that hatches; a cocoon that opens; a blow against something soft and wet; a blade that cuts into something wet; armor of shell that cracks, wet inside; a soft creature that bursts; a wet creature that falls; a wall of flesh that gives way; blood that spurts; a thick drop that falls; a boot that sinks into sludge; a boot that is pulled out of sludge; a quick step through a slimy puddle; slime that lets go and lands; a drain that gulps; a door of flesh; something wet that is dragged (loop); a creature that breathes with fluid in its lungs (loop); thick goo that pours (loop); a thick pool that bubbles (loop); sludge in a pipe (loop); a vent that pulses with slime (loop); a small bone that snaps; an axe that goes through bone; a mace that crushes ribs; a skull that splits; a long bone that splinters; a spine that breaks joint by joint; a sword that takes off a limb; a blade that is twisted in bone; a blow that crushes bone and drags through; a finishing blow: crack, crunch, tear and fall; an arrow that hits a body; an arrow that is pulled out of a body; a bullet that hits water; a bullet that hits a body; steam that escapes; a boot in deep mud.
- **Words for the wet ones**: thicker or runnier, stickier or more slippery, bubblier, wetter or drier, bouncier. Each changes its own layers: "an alien egg hatching, stickier and bubblier".

### Anything else

A thing without a recipe is designed on the spot from what it is made of and what it does, such as "a drawbridge lowering". The result says that it is new, and from which parts it was built.

- **Hit**: something strikes, lands or closes.
- **Break**: it goes to pieces.
- **Crack**: it gets a crack or snaps.
- **Click**: a latch, a switch, a lock.
- **Pop**: a seal or a bubble lets go.
- **Tear**: it is ripped.
- **Whoosh**: it moves fast through the air.
- **Flap**: a sheet or a wing that beats or unfolds.
- **Scrape**: it is dragged or slides along something (can loop).
- **Grind**: something heavy turns or moves with resistance (can loop).
- **Creak**: it bends under a load, or a hinge (can loop).
- **Rattle**: loose pieces shake (can loop).
- **Roll**: it rolls (can loop).
- **Spin**: it turns fast (can loop).
- **Ratchet**: teeth click past, as in a winch or clockwork (can loop).
- **Squeeze**: it is pressed or stretched.
- **Pour**: grains or liquid flow (can loop).
- **Bubble**: air rises through liquid (can loop).
- **Drip**: drops fall (can loop).
- **Hiss**: gas escapes (can loop).
- **Hum**: a steady motor or field (can loop).
- **Buzz**: electricity or a fault (can loop).
- **Burn**: a flame (can loop).
- **Rumble**: deep shaking (can loop).
- **Grow**: it spreads or forms, slowly at first.
- **Shimmer**: light, magic, an apparition (can loop).

Materials: wood, metal, stone, glass, ice, crystal, ceramic, bone, paper, cloth, leather, rope, plastic, rubber, earth, sand, plants, flesh, slime, water, air, steam, fire, electricity, magic, machine.

### Basic sounds

200 simple sounds from our own synthesizer, ready at once, as stand-ins: ui (10), motion (10), status (10), reward (10), step (10), move (10), hit (10), break (10), door (10), melee (10), gun (10), blast (10), scifi (10), machine (10), power (10), air (10), water (10), magic (10), beast (10), world (10).

## What it cannot do

- **No singing and no speech.** There is a choir pad, and short shouts and breaths for effects.
- **No recordings yet** of dogs, cats, horses, babies, crowds, church bells, phones, trains and helicopters, among others. Such a request is refused with the reason, and nothing is faked.
- **No imitation** of an artist, a song, a film or a game. Describe the feeling instead.
- **It cannot hear.** It measures levels, tone and faults. Whether something is beautiful is for your ears.
- **Windows only** for now.

## Tools for an AI app

| Tool | What it does |
|---|---|
| `basic_sounds` | Get basic game sounds |
| `change_song` | Change a song |
| `change_sound_effects` | Change a sound |
| `check_progress` | Check progress |
| `design_sound` | Design a new sound |
| `export_project` | Export as other file types |
| `forget_taste` | Forget a taste rule |
| `list_projects` | List projects |
| `make_game` | Make a whole game's audio |
| `make_song` | Make a song |
| `make_sound_effects` | Make sound effects |
| `measure_song` | Measure a song |
| `my_samples` | The user's own sounds |
| `plan_game` | Plan a whole game |
| `remember_taste` | Remember what the user likes |
| `show_game` | Show a planned game |
| `show_project` | Show a project |
| `show_taste` | Show the user's taste |
| `sound_help` | What it can make |
| `stop_work` | Stop the current work |
| `undo_change` | Undo the last change |
