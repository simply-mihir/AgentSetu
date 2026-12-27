"""
Different words for the same product, including common Hindi names.

Works without an LLM. Each line is one kind of product. Only true synonyms belong
here: a broader word or an accessory would bring up things nobody asked for.
"""
from ai.intent_parser import normalize_word, tokenize

_GROUPS = """
mobile, phone, smartphone, cellphone, handset
television, tv
refrigerator, fridge
earphone, earbud, headphone, headset
charger, adapter, adaptor
power bank, powerbank
pen drive, pendrive, flash drive, thumb drive
watch, wristwatch, smartwatch
sofa, couch, settee
wardrobe, almirah, cupboard
rug, carpet
curtain, drape
blanket, quilt, comforter, razai
bedsheet, bed sheet
trousers, pants
t-shirt, tshirt, tee
sweater, pullover, jumper
sneaker, sports shoe, running shoe
slipper, chappal, flip flop
sunglasses, goggles, shades
backpack, rucksack
handbag, purse
suitcase, trolley bag
moisturiser, moisturizer, lotion
perfume, fragrance, attar
diaper, nappy
detergent, washing powder
turmeric, haldi
honey, shahad
ghee, clarified butter
atta, wheat flour
gram flour, besan
semolina, sooji, suji, rava
rice, chawal
lentil, dal, daal, dahl
chickpea, chana, garbanzo
cumin, jeera, zeera
coriander, dhania, cilantro
chilli, chillies, chili, mirch, mirchi
black pepper, kali mirch
cardamom, elaichi
clove, laung
cinnamon, dalchini
asafoetida, hing
mustard, sarson, rai
fenugreek, methi
carom, ajwain
saffron, kesar
jaggery, gur, gud
sugar, cheeni
salt, namak
tea, chai
milk, doodh
curd, dahi, yogurt, yoghurt
paneer, cottage cheese
potato, aloo
onion, pyaz
ginger, adrak
garlic, lahsun, lehsun
almond, badam
cashew, kaju
raisin, kishmish
peanut, groundnut, moongphali
biscuit, cookie, cookies
soft drink, cold drink, soda
"""

Term = frozenset[str]  # the stems of one word or phrase; all must be present


def _build() -> dict[Term, set[Term]]:
    table: dict[Term, set[Term]] = {}
    for line in _GROUPS.strip().splitlines():
        group = {frozenset(tokenize(term)) for term in line.split(",")}
        for term in group:
            table.setdefault(term, set()).update(group - {term})
    return table


_SYNONYMS = _build()


def alternatives(words: list[str]) -> dict[str, set[Term]]:
    """
    Other names for each of the requested words. A phrase such as "black pepper"
    is found when all its words were requested; its other names then stand for each.
    """
    stems = {normalize_word(w) for w in words}
    found: dict[str, set[Term]] = {stem: set() for stem in stems}
    # Longest first, so "kali mirch" means pepper and its "mirch" does not also mean chilli.
    taken: set[str] = set()
    for term in sorted((t for t in _SYNONYMS if t <= stems), key=lambda t: (-len(t), sorted(t))):
        if term & taken:
            continue
        taken |= term
        for stem in term:
            found[stem] |= _SYNONYMS[term]
    return found
