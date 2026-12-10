@echo off
rem soft FFR - lancement local (phase 1, disque partagé)
cd /d "%~dp0"
python -m pip install --quiet -r requirements.txt
start "" http://localhost:8765
python app\serveur.py
