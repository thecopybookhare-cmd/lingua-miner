#!/bin/bash
# Starts LinguaMiner and opens the app in the browser (macOS and Linux).
cd "$(dirname "$0")"
exec .venv/bin/python -m app.desktop --browser
