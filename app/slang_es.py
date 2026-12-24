"""The words the English Wiktionary uses most to explain slang, with their
everyday Spanish.

The translator renders them badly or too formally: «cop» is «oficial de
policía», «dough» is «masa» and «chick», «polluelo». They come from counting the
definitions in the French index; whatever isn't here the translator handles.
"""

_LINES = {
    "noun": """
niño: kid, child
crío: nipper
mocoso: brat
cabrón: bastard, prick, dick, dickhead, swine, motherfucker
gilipollas: asshole, arsehole, wanker, shithead
hijo de puta: son of a bitch, son of a whore
capullo: jerk
polla: cock
coño: pussy, cunt
zorra: bitch, slut
puta: whore
idiota: idiot, fool, imbecile, moron, stupid person, nitwit, dimwit, twit
poli: cop, police officer, policeman, rozzer
tío: guy, dude, bloke, chap
tipo: man, fellow
colega: buddy, bro, mate, pal
amigo: friend
novio: boyfriend
novia: girlfriend
chica: girl, chick, hottie, bombshell
mujer: woman
abuela: granny
borracho: drunkard, drunk
loco: nutter, nutcase, nut
bicho raro: weirdo
fracasado: loser
inútil: good-for-nothing, completely unskilled person
primo: sucker
gallina: wimp, coward, wet blanket
chivato: snitch
tacaño: cheapskate
coñazo: pain in the arse, pain in the ass, pain in the neck, drag
pesado: annoying person
dinero: money, cash
pasta: dough, dosh
cosa: thing
cosas: stuff
chisme: thingamajig, thingamabob
lío: mess, jumble
desastre: shambles
tontería: nonsense, bullshit, crap, trifle
mierda: shit, piece of shit
cárcel: prison, jail
cara: face, mug
viejo: old man
pueblucho: village, backwater, podunk
país de origen: old country
desastre: bloody mess, goddamn mess
negro: black person
ropa: piece of clothing
libro: any book
médico: medic, doc
fulano: what's-his-face
árabe, magrebí: synonym of beur, man of maghrebi descent born and living in france
cabeza: head, noggin
boca: mouth, gob
barriga: belly
culo: ass, arse, butt, bum, buttocks
teta: tit, boob, breast
cojón: ball
pierna: leg
pie: foot
mano: hand
cama: bed
casa: pad
fiesta: party, bash, do
curro: job, employer
empresa: company
jefe: chef
comida: food, grub, nosh
café: coffee
vino peleón: plonk
hierba: weed, cannabis, ganja
maría: marijuana
porro: joint
cigarro: cigarette
coca: cocaine
pedo: fart
puñetazo: punch
paliza: thrashing, beating, hiding
suerte: luck
mala suerte: bad luck
morreo: french kiss
mamada: blowjob
peli porno: skin flick, porn movie, blue movie, porno
bici: bike
coche: car, ride, whip, wheels
zapato: shoe
paraguas: umbrella
pantalones: pants, trousers
navaja: knife
cotilleo: gossip
paleto: yokel, rube, hick
hermano: brother
año: year
problema: problem
enfado: anger
curda: bender
discoteca: ellipsis of boîte de nuit, nightclub
""",
    "verb": """
irse: leave, go away
largarse: get out of here, get lost, clear off, fuck off, skidaddle, bail out, beat it
callarse: shut up
morir: die
palmarla: snuff it, kick the bucket, croak
matar: kill
comer: eat
beber: drink
robar: steal, rob
mangar: pinch, nick
pegar: hit
follar: fuck, shag, screw, hump
cagar: defecate, shit
cagarse encima: soil oneself, poop one's pants
hacerse una paja: masturbate, jerk off, wank
cagarla: screw up, fuck up
meter la pata: mess up, goof up
fallar: fail
pasarse: overdo it
presumir: show off
molestar: annoy, bug, bother, irritate, get on someone's nerves
despedir, echar: fire
vomitar: puke, throw up
pillar: arrest, catch, nab, bust
entender: understand
echar la bronca: give a roasting
ligar: chat up, cruise for sexual partners
estar colocado: be high
ir sobre ruedas: be going well
quedarse a dormir: flop
tirarse un pedo: blow off
recoger a alguien: pick up
cabrear: piss off
estar harto: be fed up, be sick and tired
rayarse: freak out
liarse: tie oneself in knots
costar un ojo de la cara: be expensive, cost an arm and a leg
reírse: laugh
divertirse: be amused
irse de fiesta: party
pasarlo bomba: have a great time, have a ball
equivocarse: get it wrong
cargar con: get stuck with
zamparse: put away
encantar: love or to like
burlarse: make fun, make fun of, mock
no importar: not give a damn, not care
currar: work
apestar: stink
darse prisa: get a move on
charlar: chat
discutir: argue
pasarlo mal: have a hard time
dar: give
hacer: do
romper: break
molar: rock
""",
    "adj": """
loco: crazy, nuts, bonkers, mad, nutty, insane, gaga, barking
estúpido: stupid, dumb, silly, very stupid, thick as a brick, dumb as a post
idiota: idiotic
borracho: drunk, very drunk, hammered
divertido: funny
desternillante: hilarious, side-splitting
aburrido: boring, dull
pesado: annoying, pesky, irritating, frustrating
agotado: exhausted
hecho polvo: knackered
agotador: exhausting
genial: cool, awesome, great, excellent, wicked, very enjoyable
increíble: unbelievable, incredible
atractivo: sexy, hot, smoking hot
mono: cute
feo: ugly
malo: bad
cutre: crappy, lame
pésimo: lousy
de mierda: shitty, shit, crap
asqueroso: yucky, bloody disgusting
hortera: tacky, cheesy
raro: weird, strange, unusual
turbio: dodgy
gruñón: grumpy
tacaño: stingy
cobarde: cowardly, chicken
valiente: courageous, daring
con cojones: ballsy, testicled, testiculated
cachas: beefy, built
astuto: cunning
difícil: difficult
jodido: fucked, done for
maldito: bloody, fucking, damned
menudo: hell of a
serio: serious
vale: ok
""",
    "adv": """
muy: very, bloody, extremely
de verdad: really
directamente: straight out, bluntly
justo, de lleno: slap-bang, smack-dab
rápido: quickly
en un periquete: in a flash, in two shakes
mucho: much, a lot, lot
""",
    "intj": """
joder: fuck, fucking hell, bloody hell
mierda: shit
sí: yeah, synonym of oui
hola: hi, hello
eh: stresses or emphasizes a fact or event
""",
}

# category -> {English: Spanish}
FIXED = {pos: {en.strip(): es for line in text.strip().splitlines()
               for es, _, words in [line.partition(": ")] for en in words.split(",")}
         for pos, text in _LINES.items()}
