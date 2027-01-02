from app import conjugation, forms

# simulated (form, LanguageTool tag) so as not to depend on the real dictionary
_ROWS = [
    ("menjo", "VMIP1S0C"), ("menges", "VMIP2S00"), ("menja", "VMIP3S00"),
    ("mengem", "VMIP1P00"), ("mengeu", "VMIP2P00"), ("mengen", "VMIP3P00"),
    ("menge", "VMIP1S0V"),                 # valenciana: pierde frente a 'menjo'
    ("mengi", "VMSP1S0Y"), ("mengis", "VMSP2S0Y"), ("mengi2", "VMSP3S0Y"),
    ("menja", "VMM02S00"), ("mengi", "VMM03S0Y"),
    ("menjar", "VMN00000"), ("menjant", "VMG00000"), ("menjada", "VMP00SF0"), ("menjat", "VMP00SM0"),
]


def _rows(t, tense):
    return next(te["rows"] for m in t["moods"] for te in m["tenses"] if te["tense"] == tense)


def test_conjugation_parses_and_prefers_central(monkeypatch):
    monkeypatch.setattr(forms, "verb_forms", lambda lemma: _ROWS)
    t = conjugation.table("menjar")
    assert [n["form"] for n in t["nonfinite"]] == ["menjar", "menjant", "menjat"]       # and not «menjada»
    # the central form 'menjo' wins, not the Valencian 'menge'
    assert _rows(t, "Present") == [["jo", "menjo"], ["tu", "menges"], ["ell/ella", "menja"],
                                   ["nosaltres", "mengem"], ["vosaltres", "mengeu"], ["ells/elles", "mengen"]]
    assert t["moods"][-1]["tenses"][0]["rows"] == [["(tu)", "menja"], ["(ell/ella)", "mengi"]]


def test_the_pasts_that_catalan_says(monkeypatch):
    """The table only had «mengí», which is for books."""
    monkeypatch.setattr(forms, "verb_forms", lambda lemma: _ROWS)
    t = conjugation.table("menjar")
    assert _rows(t, "Passat perifràstic")[0] == ["jo", "vaig menjar"] and _rows(t, "Perfet")[3] == ["nosaltres", "hem menjat"]


def test_conjugation_empty_without_forms(monkeypatch):
    monkeypatch.setattr(forms, "verb_forms", lambda lemma: [])
    assert conjugation.table("inexistent") == {} and conjugation.verb_of("inexistent", "VERB") == ""


def test_of_two_forms_the_one_that_is_said(monkeypatch):
    """The dictionary gives them all, in alphabetical order: «jo fora», «tu mengesses», «tu vares»."""
    rows = {"ser": [("soc", "VSIP1S00"), ("fora", "VSIC1S00"), ("seria", "VSIC1S00"), ("fora", "VSSI1S03"), ("fos", "VSSI1S01"),
                    ("fores", "VSSI2S03"), ("fosses", "VSSI2S05"), ("fossis", "VSSI2S02"), ("essent", "VSG00000"), ("sent", "VSG00000"),
                    ("estat", "VSP00SM0"), ("sigut", "VSP00SM0")],
            "anar": [("vaig", "VMIP1S00"), ("vares", "VMIP2S00"), ("vas", "VMIP2S00"), ("anem", "VMIP1P00"), ("vam", "VMIP1P00")],
            "sortir": [("surt", "VMIP1S00"), ("surto", "VMIP1S0C")], "treure": [("trac", "VMIP1S00"), ("trec", "VMIP1S00"), ("trauen", "VMIP3P00"), ("treuen", "VMIP3P00")],
            "veure": [("veent", "VMG0000V"), ("veient", "VMG00000"), ("veig", "VMIP1S00")]}
    monkeypatch.setattr(forms, "verb_forms", lambda lemma: rows[lemma])
    ser = conjugation.table("ser")
    assert _rows(ser, "Condicional") == [["jo", "seria"]]
    assert ser["moods"][1]["tenses"][0]["rows"] == [["jo", "fos"], ["tu", "fossis"]]
    assert [n["form"] for n in ser["nonfinite"]] == ["ser", "sent, essent", "estat, sigut"]
    assert _rows(ser, "Perfet")[0] == ["jo", "he estat, he sigut"]
    assert [form for _, form in _rows(conjugation.table("anar"), "Present")] == ["vaig", "vas", "va", "anem", "aneu", "van"]
    assert _rows(conjugation.table("sortir"), "Present") == [["jo", "surto"]] and _rows(conjugation.table("treure"), "Present")[0] == ["jo", "trec"]
    assert conjugation.table("veure")["nonfinite"][1]["form"] == "veient"
