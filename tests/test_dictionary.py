from app.dictionary import Dictionary, parse_bidix

BIDIX = """<?xml version="1.0"?>
<dictionary>
  <section id="main" type="standard">
    <e><p><l>perro<s n="n"/><s n="m"/></l><r>gos<s n="n"/><s n="m"/></r></p></e>
    <e><p><l>can<s n="n"/><s n="m"/></l><r>gos<s n="n"/><s n="m"/></r></p></e>
    <e><p><l>echar<b/>de<b/>menos<s n="vblex"/></l><r>trobar<b/>a<b/>faltar<s n="vblex"/></r></p></e>
    <e r="LR"><p><l>solo<s n="adj"/></l><r>sol<s n="adj"/></r></p></e>
    <e><p><l>gato<g><b/>montés</g><s n="n"/></l><r>gat<g><b/>salvatge</g><s n="n"/></r></p></e>
    <e><p><l>agua<v n="gen"/><s n="n"/></l><r>aigua<v n="gen"/><s n="n"/></r></p></e>
  </section>
</dictionary>"""


def test_lookup_catalan_to_spanish():
    d = Dictionary(parse_bidix(BIDIX))
    assert d.lookup("gos") == [("perro", "n"), ("can", "n")]
    assert d.lookup("trobar a faltar") == [("echar de menos", "vblex")]
    assert d.lookup("GOS") == [("perro", "n"), ("can", "n")]  # case-insensitive
    assert d.lookup("inexistent") == []


def test_metadix_tags_g_and_v():
    d = Dictionary(parse_bidix(BIDIX))
    assert d.lookup("gat salvatge") == [("gato montés", "n")]
    assert d.lookup("aigua") == [("agua", "n")]


# apertium-fra-spa swaps the sides: <l>=French, <r>=Spanish → src="l"
FR_BIDIX = """<?xml version="1.0"?>
<dictionary>
  <section id="main" type="standard">
    <e><p><l>chat<s n="n"/></l><r>gato<s n="n"/></r></p></e>
    <e><p><l>manger<s n="vblex"/></l><r>comer<s n="vblex"/></r></p></e>
    <e><p><l>eau<s n="n"/></l><r>agua<s n="n"/></r></p></e>
  </section>
</dictionary>"""


def test_lookup_french_to_spanish_left_oriented():
    d = Dictionary(parse_bidix(FR_BIDIX, src="l"))
    assert d.lookup("chat") == [("gato", "n")]
    assert d.lookup("manger") == [("comer", "vblex")]
    assert d.lookup("EAU") == [("agua", "n")]        # case-insensitive
    # with the default orientation (src="r") it would be indexed backwards
    d_r = Dictionary(parse_bidix(FR_BIDIX))
    assert d_r.lookup("gato") == [("chat", "n")]


def test_what_is_only_for_the_other_way_goes_last():
    """The file is in alphabetical order, and «henchido» is there for who translates from
    Spanish: «ple» is «lleno»."""
    xml = """<dictionary><section>
      <e r="LR"><p><l>henchido<s n="adj"/></l><r>ple<s n="adj"/></r></p></e>
      <e><p><l>lleno<s n="adj"/></l><r>ple<s n="adj"/></r></p></e>
      <e r="RL"><p><l>repleto<s n="adj"/></l><r>ple<s n="adj"/></r></p></e>
      <e r="LR"><p><l>colmado<s n="adj"/></l><r>curull<s n="adj"/></r></p></e>
      </section></dictionary>"""
    index = parse_bidix(xml)
    assert [es for es, _ in index["ple"]] == ["lleno", "repleto", "henchido"]
    assert [es for es, _ in index["curull"]] == ["colmado"]          # better than nothing


def test_from_french_the_mark_is_the_contrary():
    xml = """<dictionary><section>
      <e r="RL"><p><l>dupe<s n="adj"/></l><r>cándido<s n="adj"/></r></p></e>
      <e r="LR"><p><l>dupe<s n="adj"/></l><r>ingenuo<s n="adj"/></r></p></e>
      </section></dictionary>"""
    assert [es for es, _ in parse_bidix(xml, src="l")["dupe"]] == ["ingenuo", "cándido"]


def test_of_two_equal_entries_the_one_that_goes_both_ways_counts():
    xml = """<dictionary><section>
      <e r="LR"><p><l>rico<s n="adj"/></l><r>ric<s n="adj"/></r></p></e>
      <e r="LR"><p><l>pudiente<s n="adj"/></l><r>ric<s n="adj"/></r></p></e>
      <e><p><l>adinerado<s n="adj"/></l><r>ric<s n="adj"/></r></p></e>
      <e><p><l>rico<s n="adj"/></l><r>ric<s n="adj"/></r></p></e>
      </section></dictionary>"""
    assert [es for es, _ in parse_bidix(xml)["ric"]] == ["adinerado", "rico", "pudiente"]


def test_the_labels_of_the_homographs_are_not_shown():
    xml = """<dictionary><section>
      <e><p><l>vela_cirio<s n="n"/></l><r>espelma<s n="n"/></r></p></e>
      <e><p><l>_prefix_anti_<s n="adj"/></l><r>_prefix_anti_<s n="adj"/></r></p></e>
      </section></dictionary>"""
    index = parse_bidix(xml)
    assert index["espelma"] == [("vela", "n")] and "_prefix_anti_" not in index
