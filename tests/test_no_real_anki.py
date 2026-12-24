"""No test talks to a real Anki.

On the user's Mac, their Anki listens on 8767, one of the ports the app
tries (config.ANKI_PORTS). Notes that go through /ankiconnect ask for the
decks and create the language's one (anki.ensure_deck): a test that didn't
fake AnkiConnect could create a deck in their collection. Testing is against 8765,
which is free on their Mac, so as not to touch their Anki even to see the failure.
"""
import pytest
import requests


def test_tests_never_reach_a_real_anki():
    with pytest.raises(requests.ConnectionError, match="sin AnkiConnect real"):
        requests.post("http://127.0.0.1:8765", json={"action": "deckNames", "version": 6},
                      timeout=2)
