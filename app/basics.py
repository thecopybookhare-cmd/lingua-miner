"""Everyday words, with their everyday meaning.

Dictionaries order precisely the most used ones badly: «avoir» started with
«depósito», «can» with «cerrar», «like» with «caer bien» and «Uhr» with «reloj».
They turn up in every sentence, so what they say first is written here. It is a
hand review of the most frequent ones in each language: only those that came
out wrong are listed. The rest of the dictionary still follows, and if the
translated sentence says a different sense, that one is highlighted. All into
Spanish.

One per line, "word = Spanish, Spanish". With a "-", a meaning that the line is not believed
about: the translator always says «trucha» for «truita», and here it is nearly always an
omelette. It is still shown, after the others. Section "" applies to any part of
speech: these are words the analyser is unsure about.
"""

from . import catalan_words, spanish_words

_BOOK = {
    "fr": {
        "": """
quelqu' = alguien
ouais = sí
hein = eh, ¿no?
ben = pues, bueno
euh = eh
chuis = estoy, soy
pourri = podrido, malo
rebeu = árabe, magrebí
flippant = espeluznante, que da miedo
mytho = mentiroso, trolero
""",
        "verb": """
être = ser, estar
avoir = tener, haber
aller = ir
faire = hacer
agir = actuar
amener = traer, llevar
appeler = llamar
arrêter = parar, dejar de, detener
battre = pegar, batir
casser = romper
coucher = acostar, acostarse
crever = reventar, morir
devenir = convertirse en, volverse
dépêcher = darse prisa, enviar
embrasser = besar, abrazar
emmener = llevar
entendre = oír, entender
falloir = hacer falta, haber que
foutre = hacer, meter, joder
garer = aparcar, estacionar
gêner = molestar
jeter = tirar, lanzar
louper = perder, fallar
manquer = faltar, echar de menos
marcher = andar, funcionar
partir = irse, marcharse
penser = pensar
plaire = gustar
poser = poner, dejar
quitter = dejar, irse de
râler = quejarse, protestar
ramener = traer, llevar de vuelta
rater = perder, fallar
recommencer = volver a empezar, volver a
régler = arreglar, pagar
rejoindre = reunirse con, alcanzar
remettre = volver a poner, entregar
rentrer = volver, entrar
retrouver = encontrar, reunirse con
réussir = conseguir, lograr
rigoler = reírse, bromear
sentir = sentir, oler
supporter = soportar, aguantar
taire = callar
tenir = tener, sujetar
tirer = tirar, disparar
tromper = engañar
virer = echar, despedir, girar
brusquer = presionar, meter prisa
dégoûter = dar asco
flipper = flipar, acojonarse
installer = instalar, sentarse
rassurer = tranquilizar, tranquilizarse
rétracter = retractarse, retirar
""",
        "noun": """
affaire = asunto, caso
amour = amor
compte = cuenta
suite = continuación, resto
bordel = desastre, lío
boîte = caja, empresa, discoteca
bout = final, trozo
bourre = prisa, borra
braquage = atraco, robo
braqueur = atracador
bureau = oficina, despacho, escritorio
copain = amigo, novio
copine = amiga, novia
coup = golpe, vez
envie = ganas
fille = hija, chica
gars = tipo, chico
gosse = crío, niño
gueule = cara, boca
marche = marcha, escalón
mec = tipo, tío
prix = precio, premio
sœur = hermana
soir = noche, tarde
ouf = loco, uf
taf = trabajo, curro
truc = cosa, truco
voiture = coche
œil = ojo
autre = otro
fiche = ficha
""",
        "adj": """
beau = guapo, bonito
cher = caro, querido
con = idiota
cool = genial, guay
crevé = agotado, reventado
désolé = lo siento, desolado
dingue = loco
drôle = gracioso, raro
fou = loco
gros = gordo, grande
haut = alto
méchant = malo
mignon = mono, lindo
moche = feo
nul = malo, inútil
ouf = loco
pareil = igual
prêt = listo
propre = limpio, propio
sale = sucio
sympa = simpático, majo
bienveillant = amable, benévolo
""",
        "adv": """
ailleurs = en otra parte
bientôt = pronto
ensuite = después, luego
pas = no
plutôt = más bien
presque = casi
puis = después, luego
tellement = tan, tanto
vite = rápido, pronto
vraiment = de verdad, realmente
""",
    },
    "ca": {
        "verb": """
ser = ser
ésser = ser
estar = estar
haver = haber
tenir = tener
agafar = coger, tomar
anar = ir
caldre = hacer falta, ser necesario
cridar = gritar, llamar
establir = establecer
estimar = querer, amar
fer = hacer
fotre = hacer, meter, joder
llevar = quitar, levantar
marxar = irse, marchar
portar = llevar, traer
posar = poner
prendre = tomar
sentir = oír, sentir
tancar = cerrar
tornar = volver
treure = sacar, quitar
trucar = llamar
""",
        "noun": """
cap = cabeza, jefe
clau = llave
feina = trabajo, faena
gana = hambre, ganas
lloc = lugar, sitio
mica = poco, pizca
noi = chico
noia = chica
partit = partido
set = sed
""",
        "adj": """
maco = guapo, bonito
nou = nuevo
""",
        "adv": """
força = muy, bastante
gaire = mucho, muy
potser = quizá, a lo mejor
prou = bastante, suficiente
""",
    },
    "de": {
        "verb": """
sein = ser, estar
haben = tener, haber
werden = (futuro), volverse, ser
anrufen = llamar
anziehen = ponerse, vestirse
aufhören = dejar de, parar
aufpassen = tener cuidado, cuidar
aufstehen = levantarse
ausziehen = quitarse, mudarse
bleiben = quedarse
entwickeln = desarrollar
erfahren = enterarse de
erklären = explicar
fallen = caer
fahren = ir, conducir
gehen = ir, andar
gelten = valer
gewinnen = ganar
halten = sujetar, parar
heißen = llamarse
holen = ir a buscar, traer
klarkommen = arreglárselas, apañárselas
kommen = venir
kriegen = recibir, conseguir
laden = cargar
lassen = dejar
lieben = querer, amar
liegen = estar, estar tumbado
lösen = resolver, soltar
meinen = querer decir, opinar
mögen = gustar, querer
müssen = tener que, deber
nennen = llamar
passen = ir bien, quedar bien
reichen = bastar, pasar
retten = salvar
schaffen = lograr
schlagen = pegar, golpear
schmecken = saber, gustar
setzen = sentarse, poner
sitzen = estar sentado
sollen = deber
spielen = jugar, tocar
spinnen = estar loco, hilar
stehen = estar, estar de pie
stellen = poner, colocar
stimmen = ser verdad, votar
treffen = encontrarse con, quedar con
tun = hacer
verlassen = dejar, abandonar
versuchen = intentar, probar
werfen = tirar, lanzar
ziehen = tirar, mudarse
einlassen = meterse en, implicarse
entschuldigen = perdonar, disculparse
finden = encontrar, parecer
freuen = alegrarse
scheißen = cagar
stören = molestar
""",
        "noun": """
art = manera, tipo
bild = foto, imagen, cuadro
bock = ganas, macho cabrío
fall = caso
folge = consecuencia, episodio
frau = mujer, señora
glück = suerte, felicidad
grund = razón, motivo
junge = chico, niño
kerl = tipo
klappe = boca, solapa
lage = situación
land = país, tierra
paar = pareja, par
preis = precio, premio
quatsch = tontería
schluss = final
stelle = lugar, puesto
uhr = hora, reloj
crush = estar colado por, amor platónico
entschuldigung = perdón, disculpa
leute = gente
typ = tipo, tío
""",
        "adj": """
fest = firme, fijo
geil = genial, cachondo
gut = bueno
leicht = fácil, ligero
nächste = próximo, siguiente
sauer = enfadado, ácido
schön = bonito
stinksauer = furioso
toll = genial
voll = lleno, borracho
weit = lejos, lejano
ehrlich = sincero
ganz = todo, entero
ganze = todo, entero
ganzen = todo, entero
ganzer = todo, entero
ganzes = todo, entero
innerlich = por dentro, -interno
krass = fuerte, flipante
richtig = correcto, de verdad
schlimm = grave, malo
""",
        "adv": """
also = así que, entonces
bestimmt = seguro
bitte = por favor, de nada
dafür = para eso, a cambio
damit = con eso
doch = sí, pero
eben = justo
eigentlich = en realidad
einfach = simplemente
endlich = por fin
ganz = muy, del todo
gar = en absoluto
genau = exactamente
gerade = ahora mismo, justo
halt = simplemente
lange = mucho tiempo
los = vamos
natürlich = claro, naturalmente
überhaupt = en absoluto
weg = fuera
wirklich = de verdad
wohl = probablemente, bien
ziemlich = bastante
echt = de verdad
selbst = mismo, incluso
ehrlich = sinceramente
gern = con gusto
mal = una vez, un momento
nur = solo
schon = ya
sonst = si no
weiter = más, adelante
""",
    },
    "en": {
        "": """
gonna = ir a
boo = bu
please = por favor
okay = vale, de acuerdo
""",
        "verb": """
be = ser, estar
have = tener, haber
do = hacer
can = poder
could = poder
will = (futuro)
would = (condicional)
should = deber
may = poder
might = poder
must = deber, tener que
answer = responder, contestar
ask = preguntar, pedir
become = convertirse en, hacerse
break = romper
bring = traer
call = llamar
care = importar
catch = coger, atrapar
check = comprobar
come = venir
drop = soltar, dejar caer
end = terminar, acabar
feel = sentir, sentirse
fight = pelear, luchar
get = conseguir, recibir, llegar
go = ir
grab = agarrar, coger
guess = suponer, adivinar
hang = colgar
happen = pasar, suceder
hold = sostener, aguantar
hurt = doler, hacer daño
keep = guardar, seguir
know = saber, conocer
leave = irse, dejar
let = dejar, permitir
lie = mentir, estar tumbado
like = gustar
look = mirar, parecer
make = hacer
matter = importar
mean = querer decir, significar
meet = conocer, encontrarse con
mind = importar
miss = echar de menos, perder
move = mover, mudarse
pick = elegir, coger
play = jugar, tocar
run = correr
say = decir
set = poner
shut = cerrar
sit = sentarse
sound = sonar, parecer
stand = estar de pie, soportar
start = empezar, comenzar
stay = quedarse
take = tomar, llevar, tardar
tell = decir, contar
thank = dar las gracias, agradecer
try = intentar, probar
turn = girar, volverse
use = usar, utilizar
wake = despertar
watch = ver, mirar, vigilar
wear = llevar puesto
wonder = preguntarse
work = trabajar, funcionar
worry = preocuparse
groan = gemir, quejarse
suck = apestar, chupar
yell = gritar
""",
        "noun": """
back = espalda
being = ser
call = llamada
care = cuidado
case = caso
company = empresa, compañía
country = país, campo
course = curso
court = tribunal, cancha
deal = trato
end = fin, final
guy = tipo, tío
hand = mano
home = casa, hogar
kid = niño, crío
line = línea, cola
lot = montón
mess = lío, desastre
mind = mente
office = oficina, despacho
part = parte, papel
party = fiesta, partido
people = gente, personas
place = lugar, sitio
play = obra de teatro, juego
point = punto
power = poder, energía
side = lado
stop = parada
stuff = cosas
time = tiempo, vez, hora
trouble = problemas, lío
way = manera, camino
woman = mujer
groan = gemido, quejido
jig = giga
kind = tipo, clase
prisoner = prisionero, preso
""",
        "adj": """
back = trasero
bad = malo
fine = bien
good = bueno
hard = difícil, duro
last = último, pasado
late = tarde, tardío
mean = malo, cruel
nice = amable, bonito
off = apagado
over = terminado
pretty = bonito, guapo
ready = listo
right = correcto, derecho
sick = enfermo
sorry = lo siento
well = bien
wrong = equivocado
close = cercano, cerca
worth = valer la pena, valer
""",
        "adv": """
anyway = de todos modos
away = lejos, fuera
back = de vuelta, atrás
even = incluso, ni siquiera
ever = alguna vez, nunca
just = solo, justo
late = tarde
later = luego, más tarde
long = mucho tiempo
maybe = quizá, a lo mejor
off = fuera
out = fuera
pretty = bastante
really = de verdad, realmente
right = bien, justo
so = tan, así que
still = todavía, aún
then = entonces, luego
too = también, demasiado
well = bien
close = cerca
kind = algo, más o menos
notoriously = notoriamente, como es sabido
""",
    },
}


def _read(text: str) -> dict[str, list[str]]:
    rows = (line.split(" = ") for line in text.strip().splitlines())
    return {word: es.split(", ") for word, es in rows}


_WORDS = {code: {kind: _read(text) for kind, text in kinds.items()} for code, kinds in _BOOK.items()}
_WORDS["es"] = {kind: _read(text) for kind, text in spanish_words.WORDS.items()}          # into English
for _kind, _text in catalan_words.WORDS.items():
    _WORDS["ca"][_kind] = _WORDS["ca"].get(_kind, {}) | _read(_text)


def senses(code: str, word: str, kind: str) -> list[tuple[str, str]]:
    """[(Spanish, part of speech)] for the word, or [] if dictionary order is fine."""
    return [(es, kind) for es in _row(code, word, kind) if es[0] != "-"]


def _row(code: str, word: str, kind: str) -> list[str]:
    book, word = _WORDS.get(code, {}), word.lower().replace("’", "'")
    kinds = [kind, ""]
    if code == "de" and kind in ("adj", "adv"):       # «er ist stinksauer»: the analyser says adverb
        kinds = [kind, "adj", "adv", ""]
    return next((r for k in kinds if (r := book.get(k, {}).get(word))), [])


def whatever_it_is(code: str, word: str) -> list[tuple[str, str]]:
    """The word's row when the analyser took it for another part of speech: «prisa», an adjective."""
    found = next(((kind, row) for kind, book in _WORDS.get(code, {}).items() if kind != "verb" and (row := book.get(word.lower()))), ("", []))
    return [(es, found[0]) for es in found[1] if es[0] != "-"]


def of_any_kind(code: str, word: str) -> bool:
    """Is it one of the "" section? There it is that word whatever the analyser, the slang or
    the line says: «flippant» is scary, and not «rayarse»."""
    return word.lower().replace("’", "'") in _WORDS.get(code, {}).get("", {})


def doubted(code: str, word: str, kind: str) -> set[str]:
    """What the translator always says for this word, and is not it: after a "-" in the list."""
    return {es[1:] for es in _row(code, word, kind) if es[0] == "-"}
