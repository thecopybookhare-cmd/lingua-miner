"""Ningún test habla con un Anki de verdad.

En el Mac del usuario, su Anki escucha en 8767, uno de los puertos que prueba
la app (config.ANKI_PORTS). Las notas que pasan por /ankiconnect piden los
mazos y crean el del idioma (anki.ensure_deck): una prueba que no simulara
AnkiConnect podía crear un mazo en su colección. Se prueba contra 8765, que
en su Mac está libre, para no tocar su Anki ni para ver el fallo.
"""
import pytest
import requests


def test_tests_never_reach_a_real_anki():
    with pytest.raises(requests.ConnectionError, match="sin AnkiConnect real"):
        requests.post("http://127.0.0.1:8765", json={"action": "deckNames", "version": 6},
                      timeout=2)
