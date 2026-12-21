"""
Registratore Azioni - sostituto di "Registratore azioni utente" (PSR) di Windows.

A ogni clic, trascinamento o azione da tastiera salva uno screenshot (con un
riquadro colorato in base al tipo di azione) in una cartella di progetto e,
alla fine, genera una pagina HTML con tutti i passi e le descrizioni modificabili.
Lo scorrimento della rotellina viene ignorato.
"""
import ctypes
import datetime
import hashlib
import html
import json
import math
import os
import io
import base64
import logging
import logging.handlers
import platform
import queue
import re
import shutil
import sys
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from ctypes import wintypes
from pathlib import Path

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog

import mss
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from pynput import keyboard, mouse
from pynput.keyboard import Key
from pynput.mouse import Button

APP = "Registratore Azioni"
VERSION = "3.3"
# Aggiornamenti: il programma guarda le Releases di GitHub e AVVISA (non scarica e non sostituisce niente).
# Conta solo una release «stabile»: non in bozza, non marcata «pre-release» e con la parola «stabile» nel titolo o nella descrizione.
GITHUB_REPO = "dom0736/registratoreazioniwindows"
AGG_PAROLA = "stabile"
AGG_OGNI_ORE = 20
EMAIL = "domenico.castaldod29@gmail.com"

# Coordinate del mouse e pixel dello schermo devono coincidere (schermi HiDPI)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RegistratoreAzioni.App")
except Exception:
    pass

# --------------------------------------------------------------------------
# Lingue: il programma è scritto in italiano; per l'inglese ogni scritta passa da tr().
# Si traduce al momento di disegnare (le scelte e i dati restano sempre in italiano), quindi cambiare lingua è immediato.
# --------------------------------------------------------------------------
LINGUE = (("it", "Italiano"), ("en", "English"))
LINGUA = "it"
_TR_CACHE: dict = {}


def lingua_sistema() -> str:
    """La lingua di Windows: italiano se è italiana, altrimenti inglese."""
    try:
        if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x10:
            return "it"
        return "en"
    except Exception:
        pass
    try:
        import locale
        loc = (locale.getlocale()[0] or os.environ.get("LANG", "") or "").lower()
        return "it" if loc.startswith("it") else ("en" if loc else "it")
    except Exception:
        return "it"


def imposta_lingua(codice) -> None:
    global LINGUA
    LINGUA = codice if codice in dict(LINGUE) else "it"
    _TR_CACHE.clear()


EN = {
    # tipi di azione, tasti, qualità
    "Clic sinistro": "Left click", "Clic destro": "Right click", "Clic centrale": "Middle click", "Doppio clic": "Double click",
    "Trascinamento": "Drag", "Tastiera": "Keyboard", "Schermata": "Screen", "Ripresa": "Resumed",
    "Clic sinistro dentro la macchina virtuale": "Left click inside the virtual machine",
    "Clic destro dentro la macchina virtuale": "Right click inside the virtual machine",
    "Clic centrale dentro la macchina virtuale": "Middle click inside the virtual machine",
    "Doppio clic dentro la macchina virtuale": "Double click inside the virtual machine",
    "Trascinamento dentro la macchina virtuale": "Drag inside the virtual machine",
    "Trascinamento (dal quadratino piccolo al riquadro grande)": "Drag (from the small square to the big box)",
    "Schermata cambiata": "Screen changed",
    "Minima": "Minimal", "Leggera": "Light", "Normale": "Normal", "Nitida": "Sharp",
    "Maiusc": "Shift", "Invio": "Enter", "Canc": "Del", "Spazio": "Space", "Freccia su": "Up arrow", "Freccia giù": "Down arrow",
    "Freccia sinistra": "Left arrow", "Freccia destra": "Right arrow", "Fine": "End", "Pag su": "Page up", "Pag giù": "Page down",
    "Stamp": "Print Screen",
    # generali
    "Sì": "Yes", "Errore": "Error", "Chiudi": "Close", "Notifiche": "Notifications", "Guida": "Guide", "Segnala": "Report",
    "Impostazioni": "Settings", "Sezioni": "Sections", "Sezione": "Section", "Nessuna": "None", "Annulla": "Cancel",
    "Salva": "Save", "Crea": "Create", "Nome": "Name", "Colore": "Color", "Apri": "Open", "Elimina": "Delete", "Scegli": "Choose",
    "Modifica": "Edit", "Riprendi": "Resume", "Ripristina": "Restore", "Apri cartella": "Open folder", "Scarica": "Download",
    "Fatto": "Done", "Passi": "Steps", "Creata": "Created", "Peso": "Size", "Vuota": "Empty", "Pausa": "Pause", "Tutto": "All",
    "Qualità": "Quality", "Metodo": "Method", "Colori": "Colors", "Finestra": "Window", "Tema": "Theme", "Scuro": "Dark", "Chiaro": "Light",
    "Compressione": "Compression", "Backup": "Backups", "Reimposta": "Reset", "Standard": "Standard",
    "Registratore azioni": "Registratore Azioni", "Un passo, uno screenshot": "One step, one screenshot",
    "Nome del progetto": "Project name", "Cosa registrare": "What to record", "Tutto lo schermo": "Whole screen",
    "Avvia registrazione": "Start recording", "Avvia registrazione avanzata": "Start advanced recording",
    "Testo digitato spento: nei passi solo pallini": "Typed text is off: steps show dots only",
    "Cambia…": "Change…", "Nessun backup": "No backups", "Nessuna sezione": "No sections", "Senza sezione": "No section",
    "«Senza sezione»": "“No section”", "Cerca": "Search",
    # benvenuto
    "Benvenuto in": "Welcome to", "Un passo, uno screenshot.": "One step, one screenshot.",
    "Inizia a registrare": "Start recording", "Guarda la demo": "Watch the demo", "Leggi la guida": "Read the guide",
    # cosa registrare
    "‹  Indietro": "‹  Back", "Solo queste": "Only these", "Tutto tranne": "All except", "Programmi aperti": "Open programs",
    "Aggiorna elenco": "Refresh list",
    "Registra tutto quello che fai sullo schermo.": "Records everything you do on the screen.",
    "Spunta i programmi da registrare. Quello che fai negli altri non viene salvato.":
        "Tick the programs to record. What you do in the others is not saved.",
    "Spunta i programmi da NON registrare. Il resto viene registrato.": "Tick the programs NOT to record. Everything else is recorded.",
    "Spunta almeno un programma, oppure scegli «Tutto».": "Tick at least one program, or choose “All”.",
    "tutto lo schermo": "the whole screen",
    # impostazioni
    "Cartella dei progetti": "Projects folder", "Nascondi barra": "Hide bar", "Testo digitato": "Typed text",
    "Sì, non registrare": "Yes, don't record", "Al posto delle lettere: •••": "Instead of letters: •••",
    "Se lo spegni, le lettere che digiti non vengono salvate: nei passi e in «Cerca» ci saranno solo pallini (•••) e dopo non si potranno più recuperare.":
        "If you turn it off, the letters you type are not saved: steps and “Search” will only show dots (•••), and they can't be recovered later.",
    "Standard   ›": "Standard   ›", "Modalità avanzata": "Advanced mode",
    "Aggiunge «Avvia registrazione avanzata»: salva anche i cambi di schermata.":
        "Adds “Start advanced recording”: it also saves screen changes.",
    "Backup da tenere": "Backups to keep", "Backup cancellati": "Deleted backups", "Gestisci   ›": "Manage   ›",
    "Demo interattiva": "Interactive demo", "Apri   ›": "Open   ›",
    "Avvisami delle nuove versioni": "Notify me of new versions", "Anche con una finestrella": "Also with a pop-up",
    "Appena c'è una versione nuova si apre a schermo, oltre che in «Notifiche».":
        "As soon as there is a new version it opens on screen, besides in “Notifications”.",
    "Avvisami dei possibili errori": "Notify me of possible errors",
    "In «Notifiche», come invito a segnalarli. Nei log restano sempre.":
        "In “Notifications”, as an invitation to report them. They always stay in the logs.",
    "Un controllo al giorno su GitHub, solo versioni stabili.": "One check a day on GitHub, stable versions only.",
    "Controlla ora": "Check now", "Dimensione, posizione e menu come all'inizio.": "Size, position and menu as at the start.",
    "Controllo in corso…": "Checking…", "Non riesco a controllare (manca internet?).": "Can't check (no internet?).",
    "È uscita una versione stabile. Scaricala e metti il nuovo file al posto di quello che usi ora: le tue registrazioni non si toccano.":
        "A stable version is out. Download it and put the new file in place of the one you use now: your recordings are not touched.",
    "Nuova versione disponibile": "New version available", "Ricordamelo dopo": "Remind me later",
    "Salta questa versione": "Skip this version", "Disattiva gli avvisi": "Turn off notifications",
    "Avvisi spenti. Li riaccendi in Impostazioni.": "Notifications off. You can turn them back on in Settings.",
    "Sensibilità": "Sensitivity", "Meno passi": "Fewer steps", "Più passi": "More steps", "Definitivo": "Permanent",
    "Info": "About", "Aggiornamento software": "Software update", "Registrazione": "Recording", "Qualità delle immagini": "Image quality",
    "Aspetto e lingua": "Appearance and language", "Cartelle e backup": "Folders and backups",
    "Notifiche e avvisi": "Notifications and alerts", "Si apre nel browser": "Opens in the browser",
    "Testo digitato, barra, modalità avanzata": "Typed text, bar, advanced mode",
    "Nuove versioni e possibili errori": "New versions and possible errors", "NUOVA VERSIONE": "NEW VERSION",
    "Sei aggiornato": "You are up to date", "Cosa cambia": "What's new", "Stato": "Status", "Scarica ora": "Download now",
    "Più tardi": "Later", "Tutte le novità sono nella pagina della versione.": "All the news is on the version page.",
    "Lingua": "Language", "Importa…": "Import…", "Italiano": "Italiano", "English": "English",
    "Scegli la cartella dei progetti": "Choose the projects folder",
    "Non riesco ad aprire la guida nel browser.": "Can't open the guide in the browser.",
    "Non riesco ad aprire la demo nel browser.": "Can't open the demo in the browser.",
    # notifiche
    "Trovato un possibile errore": "Possible error found", "Se succede ancora, premi Segnala.": "If it happens again, press Report.",
    "Notifica": "Notification", "Novità e possibili problemi. Tutto resta anche nei log.": "News and possible problems. Everything also stays in the logs.",
    "Cancella tutte": "Clear all", "Nessuna notifica.": "No notifications.", "oggi": "today", "ieri": "yesterday",
    # backup
    "Qui compaiono le registrazioni annullate.": "Cancelled recordings appear here.", "1 passo": "1 step",
    "Scegli un backup dalla lista.": "Choose a backup from the list.", "Non ci sono backup.": "There are no backups.",
    "Sicuro? Elimina": "Sure? Delete", "Si elimina per sempre. Clicca di nuovo per confermare.": "This is deleted forever. Click again to confirm.",
    "Backup eliminato.": "Backup deleted.", "Annullata": "Cancelled", "Ripresa annullata": "Resume cancelled",
    "Copia di sicurezza": "Safety copy", "data sconosciuta": "unknown date",
    # compressione
    "Compressione JPEG": "JPEG compression", "MozJPEG crea immagini molto più leggere a parità di nitidezza.":
        "MozJPEG makes much lighter images at the same sharpness.",
    "Per il testo piccolo: qualità 30, dimensione 100%, 4:4:4.": "For small text: quality 30, size 100%, 4:4:4.",
    "MozJPEG non è incluso in questa copia: userò il metodo standard.": "MozJPEG isn't included in this copy: I'll use the standard method.",
    # sezioni e registrazioni
    "Raggruppa le registrazioni, per esempio una materia o un progetto.": "Group recordings, for example by subject or project.",
    "Scegli una sezione per aprire le sue registrazioni.": "Choose a section to open its recordings.",
    "1 registrazione": "1 recording", "Apri una registrazione da un'altra cartella…": "Open a recording from another folder…",
    "Quella sezione non esiste più.": "That section no longer exists.", "‹  Sezioni": "‹  Sections",
    "Sposta in…": "Move to…", "‹  Annulla": "‹  Cancel", "Esporta file unico": "Export single file", "Ancora nessuna registrazione qui.": "No recordings here yet.",
    "Nessuna registrazione\nfuori dalle sezioni.": "No recordings\noutside the sections.", "Nessuna immagine": "No image",
    "  ·  avanzata": "  ·  advanced",
    "Si elimina la sezione vuota. Clicca di nuovo per confermare.": "The empty section is deleted. Click again to confirm.",
    "Sezione eliminata.": "Section deleted.", "Scegli una registrazione dalla lista.": "Choose a recording from the list.",
    "Era già lì.": "It was already there.", "il backup non esiste più": "the backup no longer exists",
    "sezione non valida": "invalid section", "passi.json non è valido": "passi.json is not valid",
    "Scegli la cartella della registrazione da importare": "Choose the folder of the recording to import",
    "In quella cartella non c'è un passi.json: scegli la cartella della registrazione.":
        "That folder has no passi.json: choose the folder of the recording.",
    "Scegli la sezione": "Choose the section", "La nuova registrazione verrà salvata in questa sezione.":
        "The new recording will be saved in this section.",
    "Sposta qui": "Move here", "+  Nuova sezione": "+  New section", "Scegli una voce dalla lista.": "Choose an item from the list.",
    "Modifica sezione": "Edit section", "Nuova sezione": "New section", "Sezione aggiornata.": "Section updated.",
    "Scegli la cartella del progetto": "Choose the project folder",
    "In quella cartella non c'è un passi.json: scegli la cartella del progetto.": "That folder has no passi.json: choose the project folder.",
    "Pagina HTML": "HTML page", "passi.json non è valido": "passi.json is not valid",
    "Scrivi un nome per il progetto.": "Enter a name for the project.", "Scrivi un nome per la sezione.": "Enter a name for the section.",
    "Questo nome è riservato ai backup.": "This name is reserved for backups.",
    "Esiste già una cartella con questo nome.": "A folder with this name already exists.",
    "La sezione non è vuota: sposta prima le registrazioni.": "The section is not empty: move its recordings first.",
    "Backup ripristinato ma non sono riuscito ad aggiornare la pagina": "Backup restored, but I couldn't update the page",
    # registrazione
    "Nascondi i passi": "Hide steps", "Ultimi passi": "Latest steps", "Ancora nessun passo": "No steps yet",
    "Registrazione ferma": "Recording stopped", "1 passo registrato": "1 step recorded", "Salva e apri": "Save and open",
    "Riprendi registrazione": "Resume recording", "Annulla registrazione": "Cancel recording",
    "Invio salva  ·  Esc riprende": "Enter saves  ·  Esc resumes", "Annullare la registrazione?": "Cancel the recording?",
    "Torna indietro": "Go back", "Sì, annulla": "Yes, cancel", "Invio ed Esc tornano indietro": "Enter and Esc go back",
    "Registrazione annullata (era vuota).": "Recording cancelled (it was empty).",
    "Registrazione annullata. La trovi nei backup.": "Recording cancelled. You can find it in the backups.",
    " Copia di sicurezza fatta.": " Safety copy made.", "Anche la copia di sicurezza è fallita": "The safety copy failed too",
    "Report creato sul Desktop. Non c'è un programma di posta: mandalo a": "Report created on the Desktop. No mail program found: send it to",
    "(indirizzo copiato).": "(address copied).",
    "Report creato sul Desktop: allegalo alla mail che si è aperta.": "Report created on the Desktop: attach it to the email that opened.",
    "Cosa stavo facendo e cosa è andato storto:\n\n(allega il file di report)": "What I was doing and what went wrong:\n\n(attach the report file)",
    "Se non lo vedi, controlla la barra delle applicazioni.": "If you can't see it, check the taskbar.",
}

# Frasi con dei pezzi variabili: {} resta com'è, {*} si traduce a sua volta.
_PATTERNS = [
    ("Solo {*}", "Only {*}"), ("solo {*}", "only {*}"), ("Tutto tranne {*}", "Everything except {*}"),
    ("tutto tranne {*}", "everything except {*}"), ("{} programmi", "{} programs"),
    ("{} pausa   ·   {} fine", "{} pause   ·   {} stop"), ("{}  —  (non aperto)", "{}  —  (not open)"),
    ("MozJPEG · {}   ›", "MozJPEG · {}   ›"), ("Versione {}", "Version {}"),
    ("Hai la {}  ·  versione stabile", "You have {}  ·  stable version"), ("Ultimo controllo: {*}", "Last check: {*}"),
    ("Nuova versione {} disponibile.", "New version {} available."), ("Nuova versione {} disponibile", "New version {} available"),
    ("Sei aggiornato (versione {}).", "You're up to date (version {})."), ("{}  ·  tu hai la {}", "{}  ·  you have {}"),
    ("Hai la {}. È una versione stabile: scarica il nuovo file e mettilo al posto di quello che usi ora. Le tue registrazioni non si toccano.",
     "You have {}. This is a stable version: download the new file and put it in place of the one you use now. Your recordings are not touched."),
    ("oggi {*}", "today {*}"), ("ieri {*}", "yesterday {*}"), ("successo {} volte", "happened {} times"),
    ("{} passi", "{} steps"), ("{} passi registrati", "{} steps recorded"), ("✓ {} passo salvato.{*}", "✓ {} step saved.{*}"), ("✓ {} passi salvati.{*}", "✓ {} steps saved.{*}"),
    ("{} registrazioni", "{} recordings"), ("{} in questa ripresa", "{} in this resume"),
    ("Progetto «{}»", "Project “{}”"), ("Fine · {}", "Stop · {}"), ("In pausa · {}", "Paused · {}"),
    ("Qualità: {}", "Quality: {}"), ("Sensibilità: {}", "Sensitivity: {}"), ("Dimensione: {}%", "Size: {}%"),
    ("Sezione «{}» creata. Ora è vuota.", "Section “{}” created. It is empty now."),
    ("Riprendi registrerà: {*}.", "Resume will record: {*}."), ("Spostata in {*}.", "Moved to {*}."),
    ("Dove metto «{}»?", "Where do I put “{}”?"), ("Ripristinato come «{}».", "Restored as “{}”."),
    ("Importata «{}».", "Imported “{}”."), ("Aperto «{}».", "Opened “{}”."), ("Creato «{}» ({} MB).", "Created “{}” ({} MB)."),
    ("Salva «{}» come file unico", "Save “{}” as a single file"),
    ("Non riesco a ripristinare: {*}", "Can't restore: {*}"), ("Non riesco ad aprirlo: {*}", "Can't open it: {*}"),
    ("Non riesco ad aprire la cartella: {*}", "Can't open the folder: {*}"), ("Non riesco a eliminarlo: {*}", "Can't delete it: {*}"),
    ("Non riesco a eliminarla: {*}", "Can't delete it: {*}"), ("Non riesco a spostarla: {*}", "Can't move it: {*}"),
    ("Non riesco a importarla: {*}", "Can't import it: {*}"), ("Non riesco ad aprire la pagina: {*}", "Can't open the page: {*}"),
    ("Non riesco a creare il file unico: {*}", "Can't create the single file: {*}"),
    ("Non riesco a leggere il progetto: {*}", "Can't read the project: {*}"), ("Non riesco a creare la cartella: {*}", "Can't create the folder: {*}"),
    ("Non riesco: {*}", "Can't: {*}"), ("Errore all'avvio: {*}", "Error at start: {*}"),
    ("Tolgo solo i passi di questa ripresa: «{}» resta com'era. I passi tolti vanno nei backup.",
     "I only remove the steps of this resume: “{}” stays as it was. Removed steps go to the backups."),
    ("Non c'è niente da salvare: la cartella vuota «{}» verrà eliminata.", "There is nothing to save: the empty folder “{}” will be deleted."),
    ("La cartella «{}» va nei backup: la puoi recuperare da Impostazioni.", "The folder “{}” goes to the backups: you can recover it from Settings."),
    ("Ripresa annullata: «{}» è com'era prima.", "Resume cancelled: “{}” is as it was before."),
    ("Non sono riuscito ad annullare. «{}» è rimasta com'era.{*}", "I couldn't cancel. “{}” stayed as it was.{*}"),
    ("Errore nel salvare. I passi sono in «{}».{*}", "Error while saving. The steps are in “{}”.{*}"),
    (" Non rinominato: resta «{}».", " Not renamed: it stays “{}”."), (" Errori: {} (il primo: {}).", " Errors: {} (the first: {})."),
    ("Report non creato ({}). Scrivi a {}.", "Report not created ({}). Write to {}."), ("Segnalazione {} {}", "Report {} {}"),
    ("{} è già aperto: l'ho riportato in primo piano.", "{} is already open: I brought it to the front."),
    # titoli dei passi
    ("Scorciatoia {*}", "Shortcut {*}"), ("Premuto {*}", "Pressed {*}"), ("Digitato «{}» e premuto {*}", "Typed «{}» and pressed {*}"),
    ("Digitato «{}»", "Typed «{}»"), ("tasto {}", "key {}"), ("{} (ripresa)", "{} (resumed)"),
    ("Registrazione ripresa · {*}, ore {}", "Recording resumed · {*}, at {}"),
    # finestre
]
_EN_GIORNI = {"lunedì": "Monday", "martedì": "Tuesday", "mercoledì": "Wednesday", "giovedì": "Thursday", "venerdì": "Friday",
              "sabato": "Saturday", "domenica": "Sunday"}
_EN_MESI = {"gennaio": "January", "febbraio": "February", "marzo": "March", "aprile": "April", "maggio": "May", "giugno": "June",
            "luglio": "July", "agosto": "August", "settembre": "September", "ottobre": "October", "novembre": "November",
            "dicembre": "December"}
_RX_DATA = re.compile(r"(lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica) (\d{1,2}) (gennaio|febbraio|marzo|aprile|maggio|giugno|"
                      r"luglio|agosto|settembre|ottobre|novembre|dicembre) (\d{4})")


def _compila_pattern(it: str, en: str):
    pezzi = re.split(r"(\{\*\}|\{\})", it)
    rx, rec = "", []
    for p in pezzi:
        if p == "{}":
            rx += "(.*?)"
            rec.append(False)
        elif p == "{*}":
            rx += "(.*?)"
            rec.append(True)
        else:
            rx += re.escape(p)
    return re.compile(rx, re.S), en, rec


_RX_EN = [_compila_pattern(a, b) for a, b in _PATTERNS]


def _tr_uno(s: str) -> str:
    r = EN.get(s)
    if r is not None:
        return r
    m = _RX_DATA.fullmatch(s)
    if m:
        return f"{_EN_GIORNI[m.group(1)]} {m.group(2)} {_EN_MESI[m.group(3)]} {m.group(4)}"
    for rx, en, rec in _RX_EN:
        m = rx.fullmatch(s)
        if m:
            parti = [tr(g) if r_ else g for g, r_ in zip(m.groups(), rec)]
            # data e simili dentro i pezzi tradotti
            return en.replace("{*}", "{}").format(*parti)
    return s


def tr(s):
    """Traduce una scritta dell'interfaccia nella lingua scelta (l'italiano resta com'è)."""
    if LINGUA == "it" or not isinstance(s, str) or len(s) < 2:
        return s
    r = _TR_CACHE.get(s)
    if r is not None:
        return r
    out = _tr_uno(s)
    if out == s:
        if "\n" in s:                                    # un testo su più righe: riga per riga
            out = "\n".join(tr(r_) for r_ in s.split("\n"))
        else:
            for sep in ("  ·  ", " · ", " — ", "+"):          # pezzi separati da un punto centrale
                if sep in s:
                    out = sep.join(tr(r_) for r_ in s.split(sep))
                    break
    if len(_TR_CACHE) > 4000:
        _TR_CACHE.clear()
    _TR_CACHE[s] = out
    return out


class CanvasT(tk.Canvas):
    """Canvas che traduce da solo le scritte (create_text e itemconfigure(text=...))."""

    def create_text(self, *a, **kw):
        if LINGUA != "it" and isinstance(kw.get("text"), str):
            kw["text"] = tr(kw["text"])
        return super().create_text(*a, **kw)

    def itemconfigure(self, tagOrId, cnf=None, **kw):
        if LINGUA != "it" and isinstance(kw.get("text"), str):
            kw["text"] = tr(kw["text"])
        if cnf is None:
            return super().itemconfigure(tagOrId, **kw)
        return super().itemconfigure(tagOrId, cnf, **kw)

    itemconfig = itemconfigure


# Scritte della pagina HTML (testi e attributi, così come stanno nel modello). Si applicano in ordine.
HTML_EN = [
    ('title="Cerca nei passi (Ctrl+K)"', 'title="Search the steps (Ctrl+K)"'),
    ('</span>Cerca</button>', '</span>Search</button>'),
    ('title="Stampa e salva (Ctrl+P)"', 'title="Print and save (Ctrl+P)"'),
    ("Clicca sul titolo o su una descrizione per modificarla, o sul cestino di un'immagine per togliere il passo: la copia si salva in una nuova cartella «_modificato».",
     "Click the title or a description to edit it, or the trash can on an image to remove the step: the copy is saved in a new folder “_modificato”."),
    ('id="bann" type="button">Annulla<', 'id="bann" type="button">Cancel<'),
    ('id="bsal" type="button">Salva copia<', 'id="bsal" type="button">Save copy<'),
    ('<h2 id="tvt">Cerca<small', '<h2 id="tvt">Search<small'),
    ('Chiudi (Esc)', 'Close (Esc)'),
    ('placeholder="Cerca parole nei passi…"', 'placeholder="Search words in the steps…"'),
    ('title="Distingui maiuscole e minuscole"', 'title="Match case"'),
    ('>Tutte le parole<', '>All words<'), ('>Una qualsiasi<', '>Any word<'), ('>Frase esatta<', '>Exact phrase<'), ('>Filtri<', '>Filters<'),
    ('-parola esclude una parola · "tra virgolette" cerca una frase', '-word excludes a word · "in quotes" searches a phrase'),
    ('<span>Cerca in</span>', '<span>Search in</span>'), ('>Descrizioni<', '>Descriptions<'), ('>Testi digitati<', '>Typed text<'),
    ('>Titoli delle finestre<', '>Window titles<'), ('<span>Azione</span>', '<span>Action</span>'),
    ('data-t="1">Tutte<', 'data-t="1">All<'), ('data-t="0">Nessuna<', 'data-t="0">None<'),
    ('<span>Finestra</span>', '<span>Window</span>'), ('placeholder="Trova una finestra…"', 'placeholder="Find a window…"'),
    ('<span>Mostra solo</span>', '<span>Show only</span>'),
    ('title="Passi con la descrizione cambiata"', 'title="Steps with a changed description"'),
    ('>Descrizioni modificate<', '>Edited descriptions<'), ('<span>Ora</span>', '<span>Time</span>'),
    ('title="Dalle"', 'title="From"'), ('title="Alle"', 'title="To"'), ('>Azzera filtri<', '>Reset filters<'),
    ('>Prima di salvare: collega la cartella<', '>Before saving: connect the folder<'),
    ('Per creare la copia, il browser deve poter scrivere nella cartella che contiene i tuoi progetti. Windows ti farà scegliere la cartella: di solito basta farlo una volta.',
     'To create the copy, the browser must be able to write to the folder that contains your projects. Windows will ask you to choose the folder: usually you only need to do it once.'),
    ('>Ho capito<', '>Got it<'),
    ("Apri l'immagine da sola", 'Open the image on its own'),
    ('title="Precedente (←)"', 'title="Previous (←)"'), ('title="Successivo (→)"', 'title="Next (→)"'),
    ('aria-label="Stampa e salva"', 'aria-label="Print and save"'), ('<h2>Stampa e salva</h2>', '<h2>Print and save</h2>'),
    ('id="spx" type="button">Chiudi<', 'id="spx" type="button">Close<'),
    ('<h3>Passi da includere</h3>', '<h3>Steps to include</h3>'),
    ('id="spt" type="button">Tutti<', 'id="spt" type="button">All<'), ('id="spz" type="button">Nessuno<', 'id="spz" type="button">None<'),
    ('<h3>Pagina</h3>', '<h3>Page</h3>'), ('riga">Formato<', 'riga">Format<'), ('riga">Orientamento<', 'riga">Orientation<'),
    ('>Verticale<', '>Portrait<'), ('>Orizzontale<', '>Landscape<'), ('riga">Margini<', 'riga">Margins<'),
    ('>Stretti<', '>Narrow<'), ('>Normali<', '>Normal<'), ('>Larghi<', '>Wide<'),
    ('<h3>Disposizione</h3>', '<h3>Layout</h3>'), ('riga">Passi per pagina<', 'riga">Steps per page<'),
    ('id="rimm">Immagini<', 'id="rimm">Images<'), ('>Grande<', '>Large<'), ('>Media<', '>Medium<'), ('>Piccola<', '>Small<'),
    ('<h3>Contenuto</h3>', '<h3>Content</h3>'),
    ('data-k="titolo">Titolo e data in alto<', 'data-k="titolo">Title and date at the top<'),
    ('data-k="descr">Descrizioni dei passi<', 'data-k="descr">Step descriptions<'),
    ('data-k="meta">Ora e finestra<', 'data-k="meta">Time and window<'),
    ('data-k="num">Numero di pagina<', 'data-k="num">Page number<'),
    ('Sfondo bianco (risparmia inchiostro)', 'White background (saves ink)'),
    ('<div class="sp-zoom">Anteprima', '<div class="sp-zoom">Preview'),
    ('title="Riduci"', 'title="Zoom out"'), ('title="Ingrandisci"', 'title="Zoom in"'), ('>Adatta<', '>Fit<'),
    ('Per il PDF scegli «Salva come PDF» come stampante nella finestra che si apre.', 'For a PDF choose “Save as PDF” as the printer in the window that opens.'),
    ('Elenco dei passi in testo Markdown (i link alle immagini sono relativi alla cartella del progetto)',
     'List of the steps as Markdown text (image links are relative to the project folder)'),
    ('>Salva elenco (.md)<', '>Save list (.md)<'), ('>Stampa / Salva PDF…<', '>Print / Save PDF…<'),
    # script
    ("'Tema chiaro'", "'Light theme'"), ("'Tema scuro'", "'Dark theme'"), ("'Clicca per modificare'", "'Click to edit'"),
    ("' passi · '", "' steps · '"), ("' · versione '", "' · version '"),
    ("'Elimina questo passo'", "'Delete this step'"), ("'Nessun passo registrato.'", "'No steps recorded.'"),
    ('Scegli la cartella che contiene il progetto ', 'Choose the folder that contains the project '),
    ('>I miei progetti<', '>My projects<'), ('>non questa<', '>not this one<'),
    ('<b>1.</b> Scegli la cartella che <b>contiene</b> il progetto', '<b>1.</b> Choose the folder that <b>contains</b> the project'),
    ('»</b>, non il progetto stesso (va bene anche la cartella con tutte le sezioni).', '»</b>, not the project itself (the folder with all the sections is fine too).'),
    ('aria-label="Premi Seleziona cartella"', 'aria-label="Press Select folder"'),
    ('>Seleziona cartella</text>', '>Select folder</text>'), ('>Altre cartelle…<', '>Other folders…<'),
    ('>Annulla</text>', '>Cancel</text>'), ('>Seleziona</text>', '>Select</text>'),
    ('<b>2.</b> Premi <b>Seleziona cartella</b> e, se il browser lo chiede, <b>Consenti modifiche</b>.',
     '<b>2.</b> Press <b>Select folder</b> and, if the browser asks, <b>Allow changes</b>.'),
    ("'1 modifica'", "'1 change'"), ("' modifiche'", "' changes'"),
    ('Questo è un file unico: per fare una copia modificata apri index.html dalla cartella del progetto.',
     'This is a single file: to make an edited copy, open index.html from the project folder.'),
    ('Per salvare la copia serve Microsoft Edge o Google Chrome.', 'To save the copy you need Microsoft Edge or Google Chrome.'),
    ('Il browser non permette quella cartella: scegli la cartella dei progetti (non Documenti o Desktop).',
     "The browser does not allow that folder: choose the projects folder (not Documents or Desktop)."),
    ("'Non riesco ad aprire la cartella: '", "'I can\\'t open the folder: '"),
    ("scegli la cartella che CONTIENE «", "choose the folder that CONTAINS «"),
    ("» (la cartella dei progetti o la sua sezione), non il progetto stesso", "» (the projects folder or its section), not the project itself"),
    ("Salvataggio in corso", "Saving"), ("Attendi un momento e non chiudere questa pagina.", "Please wait and do not close this page."),
    ("Preparo la cartella…", "Preparing the folder…"), ("Copio le immagini…", "Copying images…"), ("Scrivo i passi…", "Writing the steps…"),
    ("Scrivo la pagina…", "Writing the page…"), ("'Fatto'", "'Done'"), ("Mostra i dettagli <span>", "Show details <span>"),
    (">Immagini copiate<", ">Images copied<"), (">Elementi che mancano<", ">Items left<"), (">File in corso<", ">Current file<"),
    ("'Copio le immagini '", "'Copying images '"), ("✓ Creata la cartella «", "✓ Folder created «"),
    (r"». L\'originale non è cambiato.", r"». The original has not changed."),
    ("'Non sono riuscito a salvare: '", "'I couldn\\'t save: '"),
    ("'senza finestra'", "'no window'"), ("'(senza titolo)'", "'(no title)'"), ("'Filtri · '", "'Filters · '"), (":'Filtri';", ":'Filters';"),
    ("'Nessuna finestra con questo nome.'", "'No window with this name.'"),
    ("'Non ci sono passi da cercare.'", "'There are no steps to search.'"),
    ("'Copia il testo'", "'Copy the text'"), ("'Copiato!'", "'Copied!'"),
    ("' di '", "' of '"), ("' passi'", "' steps'"), ("'1 passo'", "'1 step'"), ("' passo'", "' step'"),
    ("' pagina'", "' page'"), ("' pagine'", "' pages'"), ("' selezionati'", "' selected'"), ("'Pagina '", "'Page '"),
    ("'Nessun passo corrisponde ai filtri.'", "'No step matches the filters.'"),
    ("'Nessun passo corrisponde alla ricerca.'", "'No step matches the search.'"),
    ("'Nessun passo selezionato.'", "'No step selected.'"), ("Passo '", "Step '"),
    ("'it-IT'", "'en-GB'"), ('<html lang="it"', '<html lang="en"'),
    ("Digitato «([", "Typed «(["), ("(?: e premuto (", "(?: and pressed ("),
]


def tr_html(t: str) -> str:
    """La pagina HTML nella lingua scelta (l'italiano resta com'è)."""
    if LINGUA == "it":
        return t
    for it_, en_ in HTML_EN:
        t = t.replace(it_, en_)
    return t


# Colore del riquadro per ogni tipo di azione (RGB). Stessi colori nella pagina HTML.
AZIONI = {
    "sinistro": ("Clic sinistro", (239, 68, 68)),
    "destro": ("Clic destro", (59, 130, 246)),
    "centrale": ("Clic centrale", (34, 197, 94)),
    "doppio": ("Doppio clic", (217, 70, 239)),
    "drag": ("Trascinamento", (245, 158, 11)),
    "tasto": ("Tastiera", (20, 184, 166)),
    "schermo": ("Schermata", (14, 165, 233)),
    "ripresa": ("Ripresa", (99, 102, 241)),
}

TEMA_HTML = "scuro"  # tema di partenza delle pagine HTML (lo sceglie l'utente nell'app)


# Barretta di registrazione: larghezza normale, larghezza e altezza con il pannello degli ultimi passi
BARRA_STRETTA, BARRA_LARGA = 224, 310
SENS_ALTEZZA = 164   # spazio sotto la barra per lo slider della sensibilità (registrazione avanzata)
PASSI_RIGHE, PASSI_RIGA = 5, 36
PASSI_ALTEZZA = 12 + PASSI_RIGHE * PASSI_RIGA + 16  # spazio sotto la barra (riga «Solo …» compresa)

# Finestra larga con barra laterale (Home, Sezioni, Impostazioni): misure "logiche", si moltiplicano per la scala di Windows
H_FISSA = 560                           # altezza di tutte le schermate larghe: non cambia da una all'altra
BENV_W, BENV_H = 900, 560     # benvenuto: misura iniziale della finestra
BENV_MIN = (760, 480)         # e la più piccola
LARG_APERTA, LARG_CHIUSA = 150, 64       # barra laterale a sinistra: aperta (icone e nomi) o chiusa (solo icone)
LARG_LATERALE = LARG_APERTA              # larghezza attuale (la cambia imposta_barra)
EXTRA_W = 0                              # quanto la finestra è più larga del minimo (la sceglie l'utente)
LARG_PAG = LARG_LATERALE + 570           # larghezza della finestra larga
CX, CW = LARG_LATERALE + 36, 500         # dove comincia e quanto è largo il contenuto (a destra restano 34)
COL_B = 282                              # seconda colonna dei campi affiancati (la prima parte da CX)


SCENE_ANIMATE = {"avvio", "sezioni", "impostazioni", "progetti", "scegli", "sezione_nome", "app", "backup", "compressione",
                 "notifiche"}
SLIDE_SEC = 0.30     # durata dello scorrimento delle pagine delle Impostazioni
ANIM_SEC = 0.20      # durata dell'animazione di entrata
ANIM_SCARTO = 14     # di quanto sale il contenuto (punti)


def imposta_barra(chiusa: bool):
    """Barra laterale chiusa o aperta: il contenuto e la finestra si spostano di conseguenza."""
    global LARG_LATERALE
    LARG_LATERALE = LARG_CHIUSA if chiusa else LARG_APERTA
    _ricalcola_larghezze()


def _ricalcola_larghezze():
    global LARG_PAG, CX
    LARG_PAG = LARG_LATERALE + 570 + EXTRA_W
    CX = LARG_LATERALE + 36 + EXTRA_W // 2   # il contenuto (largo 500) resta al centro dello spazio


def imposta_extra(w: int):
    """Finestra più larga del minimo: il contenuto si centra."""
    global EXTRA_W
    EXTRA_W = max(0, int(w))
    _ricalcola_larghezze()


def risorsa(nome: str) -> Path:
    """File incluso nell'exe (o accanto allo script, quando si lancia da Python)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / nome


def logo_base64() -> str:
    """Icona arrotondata (o quella di riserva), piccola, da mettere nell'HTML."""
    try:
        buf = io.BytesIO()
        icona_pil(96).save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


# --------------------------------------------------------------------------
# Configurazione
# --------------------------------------------------------------------------
CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "RegistratoreAzioni"
CONFIG_FILE = CONFIG_DIR / "config.json"
LOG_FILE = CONFIG_DIR / "log.txt"

_log = logging.getLogger("registratore")
try:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _h = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=200_000, backupCount=1, encoding="utf-8")
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    _log.addHandler(_h)
    _log.setLevel(logging.INFO)
except Exception:
    pass

MODALITA_DEFAULT = {
    "Minima": {"formato": "WEBP", "qualita": 40, "scala": 0.5},
    "Leggera": {"formato": "JPEG", "qualita": 50, "scala": 0.6},
    "Normale": {"formato": "JPEG", "qualita": 65, "scala": 0.75},
    "Nitida": {"formato": "JPEG", "qualita": 85, "scala": 1.0},
}

CONFIG_DEFAULT = {
    "cartella_radice": "",
    "modalita_corrente": "MozJPEG",
    "modalita": MODALITA_DEFAULT,
    "tasto_pausa": "f10",
    "tasto_fine": "f9",
    "registra_testo_digitato": True,
    "lingua": "",
    "pausa_digitazione_sec": 1.2,
    "tema": "scuro",
    "nascondi_barra": True,
    "backup_massimo": 10,
    "jpeg_motore": "mozjpeg",   # "mozjpeg" (cjpeg incluso nell'exe, di partenza) oppure "standard" (Pillow)
    "moz_qualita": 30,          # 10-90
    "moz_scala": 100,           # 50-100 (% della dimensione dello schermo)
    "moz_444": False,           # True = colori a piena risoluzione (bordi dei riquadri piu' netti)
    "benvenuto_visto": False,   # True dopo il popup «sembra la tua prima volta qui»
    "modalita_vm": False,       # True = nella schermata iniziale compare «Macchine virtuali» (Impostazioni)
    "vm_ritaglia": True,        # in modalità macchine virtuali: screenshot della sola finestra del programma (con tutte le sue finestre)
    "vm_sensib": 5,             # modalità avanzata: sensibilità al cambiamento dello schermo, da 1 (poche) a 10 (molte schermate)
    "vm_osserva": True,         # in modalità VM: salva un passo «Schermata cambiata» quando lo schermo della macchina cambia
    "barra_chiusa": False,      # barra laterale ridotta alle sole icone
    "animazioni": True,         # dissolvenza e piccolo scorrimento quando si cambia schermata
    "agg_popup": True,          # alla scoperta di una versione nuova, oltre che in «Notifiche», si apre anche la finestrella
    "notifiche_errori": True,   # i possibili errori (quelli che finiscono nel log) compaiono anche in «Notifiche»
    "aggiornamenti": True,      # avvisa quando su GitHub esce una versione stabile più nuova (un controllo al giorno)
    "agg_ultimo": 0,            # quando è stato fatto l'ultimo controllo (secondi, per non farne più di uno al giorno)
    "agg_ignorata": "",         # versione per cui hai scelto «Non ora»
    "sezione_corrente": "",     # sezione scelta nella Home (nome della cartella dentro la cartella dei progetti; vuoto = nessuna)
}


def unique_path(p: Path) -> Path:
    """Restituisce un percorso che non esiste ancora (aggiunge _2, _3, ...)."""
    p = Path(p)
    if not p.exists():
        return p
    i = 2
    while True:
        cand = p.with_name(f"{p.stem}_{i}{p.suffix}")
        if not cand.exists():
            return cand
        i += 1


def scrivi_testo_atomico(path: Path, testo: str) -> None:
    """Scrive in un file temporaneo e poi lo sostituisce; se qualcosa va storto il temporaneo non resta."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(testo, encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def scrivi_bytes_atomico(path: Path, dati: bytes) -> None:
    """Come scrivi_testo_atomico, ma per i byte (immagini); se qualcosa va storto il temporaneo non resta."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(dati)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def scrivi_json_atomico(path: Path, data) -> None:
    scrivi_testo_atomico(path, json.dumps(data, ensure_ascii=False, indent=2))


# ---- pulizia: niente resti che si accumulano nel tempo ----
MARCHIO = "marchio_registratore.txt"   # file incluso nell'exe: riconosce le cartelle temporanee di QUESTO programma
_marchio_aperto = None
GIORNO = 86400


def togli_tmp(cartella: Path) -> None:
    """Elimina i file .tmp rimasti da una chiusura anomala (solo nella cartella indicata)."""
    try:
        for f in Path(cartella).glob("*.tmp"):
            try:
                f.unlink()
            except OSError:
                pass
    except OSError:
        pass


def pulisci_temporanei() -> None:
    """L'exe si scompatta in una cartella _MEIxxxx dentro Temp e la toglie da solo quando si chiude.
    Se il programma viene chiuso a forza, la cartella resta: qui tolgo quelle vecchie lasciate da questo
    stesso programma (riconosciute dal marchio), mai quelle di altri programmi né quella in uso."""
    global _marchio_aperto
    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return
    try:  # tengo il marchio aperto: finché giro, nessun'altra copia può cancellare la mia cartella
        _marchio_aperto = open(risorsa(MARCHIO), "rb")
    except OSError:
        return
    ora = time.time()
    try:
        for d in Path(meipass).parent.glob("_MEI*"):
            try:
                if d == Path(meipass) or not d.is_dir() or ora - d.stat().st_mtime < GIORNO:
                    continue
                marchio, libero = d / MARCHIO, d / (MARCHIO + ".libero")
                if marchio.is_file():
                    os.replace(marchio, libero)  # fallisce se un'altra copia lo sta usando: allora non tocco nulla
                elif not libero.is_file():
                    continue  # non è una cartella di questo programma
                shutil.rmtree(d, ignore_errors=True)
            except OSError:
                continue
    except OSError:
        pass
    _log.info("Pulizia temporanei eseguita")


def carica_config() -> dict:
    cfg = json.loads(json.dumps(CONFIG_DEFAULT))
    if CONFIG_FILE.exists():
        try:
            dati = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            for k, v in dati.items():
                if k == "modalita" and isinstance(v, dict):
                    cfg["modalita"].update(v)
                else:
                    cfg[k] = v
        except Exception:
            # Config rovinata: la metto da parte, non la cancello
            try:
                CONFIG_FILE.rename(unique_path(CONFIG_FILE.with_name("config_rovinata.json")))
                vecchie = sorted(CONFIG_DIR.glob("config_rovinata*.json"), key=lambda f: f.stat().st_mtime)
                for f in vecchie[:-3]:  # ne tengo solo 3
                    f.unlink()
            except OSError:
                pass
    return cfg


# --------------------------------------------------------------------------
# Notifiche: nuove versioni e possibili errori. Restano in un file; togliere una notifica non cancella nulla dal log.
# --------------------------------------------------------------------------
NOTIFICHE_MAX = 30
_coda_errori: "queue.SimpleQueue" = queue.SimpleQueue()   # il log può scrivere da qualunque thread: l'interfaccia la svuota


def _file_notifiche() -> Path:
    return CONFIG_DIR / "notifiche.json"


def notifiche_carica() -> list:
    try:
        dati = json.loads(_file_notifiche().read_text(encoding="utf-8"))
        return [n for n in dati if isinstance(n, dict) and n.get("id") and n.get("tipo")][:NOTIFICHE_MAX]
    except Exception:
        return []


def notifiche_salva(lista: list) -> None:
    try:
        _file_notifiche().write_text(json.dumps(lista[:NOTIFICHE_MAX], ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


class GestoreNotifiche(logging.Handler):
    """Ogni riga di log di livello ERRORE finisce anche in coda per diventare una notifica (il log resta com'è)."""

    def emit(self, record):
        try:
            if record.levelno < logging.ERROR:
                return
            righe = [r for r in record.getMessage().strip().splitlines() if r.strip()]
            titolo = righe[0].rstrip(":") if righe else "Errore"
            if record.exc_info and record.exc_info[1] is not None:
                dettaglio = f"{type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
            else:
                dettaglio = righe[-1] if len(righe) > 1 else ""
            _coda_errori.put((titolo, dettaglio[:240]))
        except Exception:
            pass


_log.addHandler(GestoreNotifiche())


def versione_tupla(testo) -> tuple | None:
    """«v2.10» -> (2, 10). Se non è un numero di versione semplice (es. «v3-prova») restituisce None."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){0,3})", str(testo or "").strip(), re.I)
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def _note_release(lista, mia, fino_a) -> list:
    """Le novità scritte nelle release stabili più nuove della tua (fino a quella scelta): [[versione, [righe]], …]."""
    trovate = []
    for r in lista if isinstance(lista, list) else []:
        if not isinstance(r, dict) or r.get("draft") or r.get("prerelease"):
            continue
        v = versione_tupla(r.get("tag_name"))
        if v is None or v <= mia or v > fino_a:
            continue
        righe = []
        for riga in str(r.get("body") or "").splitlines():
            t = re.sub(r"^[\s>#*\-•+]+", "", riga).strip().replace("**", "").replace("`", "")
            if not t or re.fullmatch(r"\W*" + AGG_PAROLA + r"\W*", t, re.I):
                continue
            if re.search(r"SHA-?256|SmartScreen|Exe non firmato|Full Changelog", t, re.I):
                continue
            righe.append(t if len(t) <= 130 else t[:127].rstrip() + "…")
        trovate.append((v, str(r.get("tag_name")).lstrip("vV"), righe[:6]))
    trovate.sort(reverse=True)
    return [[ver, righe] for _v, ver, righe in trovate[:3] if righe]


def scegli_release(lista, attuale: str = VERSION):
    """Dalla lista delle release di GitHub prende la più nuova che sia stabile e più recente di quella in uso."""
    mia = versione_tupla(attuale) or (0,)
    migliore = None
    for r in lista if isinstance(lista, list) else []:
        if not isinstance(r, dict) or r.get("draft") or r.get("prerelease"):
            continue
        v = versione_tupla(r.get("tag_name"))
        if v is None or v <= mia:
            continue
        testo = f"{r.get('name') or ''}\n{r.get('body') or ''}"
        if not re.search(r"\b" + re.escape(AGG_PAROLA) + r"\b", testo, re.I):
            continue
        if migliore is None or v > migliore[0]:
            migliore = (v, r)
    if migliore is None:
        return None
    r = migliore[1]
    url = str(r.get("html_url") or "")
    if not url.startswith("https://github.com/"):
        url = f"https://github.com/{GITHUB_REPO}/releases"
    tag = str(r.get("tag_name"))
    return {"versione": tag.lstrip("vV"), "tag": tag, "url": url, "note": _note_release(lista, mia, migliore[0])}


def c_e_programma_posta() -> bool:
    """True se Windows ha un programma di posta per i link mailto: (su Windows Server spesso non c'è)."""
    try:
        import winreg
    except ImportError:
        return True  # non è Windows: ci pensa il sistema
    for radice, chiave in ((winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\mailto\UserChoice"),
                           (winreg.HKEY_CLASSES_ROOT, r"mailto\shell\open\command")):
        try:
            with winreg.OpenKey(radice, chiave):
                return True
        except OSError:
            continue
    return False


def cerca_aggiornamento(timeout: float = 6.0):
    """Una richiesta a GitHub (pubblica, senza accessi). Restituisce la release stabile più nuova oppure None.
    Se manca internet o GitHub non risponde solleva un errore: chi chiama lo gestisce."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=20",
        headers={"User-Agent": f"RegistratoreAzioni/{VERSION}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return scegli_release(json.loads(r.read().decode("utf-8")))


def salva_config(cfg: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        scrivi_json_atomico(CONFIG_FILE, cfg)
    except OSError:
        pass


def opzioni_salvataggio(fmt: str, q: int) -> dict:
    return {"JPEG": {"quality": q, "optimize": True},
            "WEBP": {"quality": q, "method": 4},
            "PNG": {"optimize": True}}[fmt]


# --------------------------------------------------------------------------
# MozJPEG (cjpeg.exe incluso nell'exe): stessa qualità con file molto più piccoli

CJPEG_REL = Path("tools") / "cjpeg.exe"
CJPEG_TIMEOUT = 20


def cjpeg_percorso():
    """Percorso di cjpeg.exe se c'è (nell'exe o accanto allo script), altrimenti None."""
    p = risorsa(str(CJPEG_REL))
    return p if p.is_file() else None


def _limita(v, a, b, default):
    try:
        return max(a, min(b, int(v)))
    except (TypeError, ValueError):
        return default


def modalita_attive(cfg: dict) -> dict:
    """Le modalità che si vedono nella schermata iniziale.
    Standard: le quattro di sempre. MozJPEG: «Minima» (WEBP) e «MozJPEG», con qualità e dimensione scelte in Impostazioni."""
    if cfg.get("jpeg_motore") != "mozjpeg":
        return cfg["modalita"]
    attive = {}
    if "Minima" in cfg["modalita"]:
        attive["Minima"] = cfg["modalita"]["Minima"]
    attive["MozJPEG"] = {"formato": "MOZJPEG",
                         "qualita": _limita(cfg.get("moz_qualita"), 10, 90, 30),
                         "scala": _limita(cfg.get("moz_scala"), 50, 100, 100) / 100,
                         "sub444": bool(cfg.get("moz_444", False))}
    return attive


def _jpeg_con_cjpeg(img, q: int, sub444: bool):
    """Comprime con cjpeg (mozjpeg) passando l'immagine da stdin e leggendo il JPEG da stdout,
    senza file temporanei. Restituisce i byte del JPEG, oppure None se qualcosa va storto."""
    exe = cjpeg_percorso()
    if exe is None:
        return None
    try:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="PPM")  # PPM: cjpeg lo legge senza decodifiche
        cmd = [str(exe), "-quality", str(q)]
        if sub444:
            cmd += ["-sample", "1x1"]
        r = subprocess.run(cmd, input=buf.getvalue(), capture_output=True, timeout=CJPEG_TIMEOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            _log.error("cjpeg ha restituito %s: %s", r.returncode, r.stderr[-300:])
            return None
        dati = r.stdout
        if len(dati) < 4 or dati[:2] != b"\xff\xd8":
            _log.error("cjpeg ha prodotto un file non valido")
            return None
        return dati
    except Exception:
        _log.exception("Errore con cjpeg")
        return None


def codifica_immagine(img, fmt: str, q: int, sub444: bool = False):
    """Restituisce (byte, formato_usato). «MOZJPEG» usa cjpeg; se manca o fallisce si salva con Pillow
    (JPEG), cosi' la registrazione non si rompe mai."""
    if fmt == "MOZJPEG":
        dati = _jpeg_con_cjpeg(img, q, sub444)
        if dati is not None:
            return dati, "MOZJPEG"
        _log.warning("MozJPEG non disponibile: salvo con Pillow")
        fmt, q = "JPEG", min(90, q + 15)  # a pari numero Pillow comprime peggio di mozjpeg
    buf = io.BytesIO()
    img.save(buf, format=fmt, **opzioni_salvataggio(fmt, q))
    return buf.getvalue(), fmt


def elenca_progetti(radice: Path) -> list:
    """Cartelle dentro `radice` che contengono un passi.json, dalla piu' recente."""
    trovati = []
    try:
        for d in Path(radice).iterdir():
            if d.is_dir() and (d / "passi.json").is_file():
                trovati.append(d)
    except OSError:
        pass
    return sorted(trovati, key=lambda d: d.stat().st_mtime, reverse=True)


# ---- sezioni: cartelle vere dentro la cartella dei progetti (una materia, un progetto, quello che vuoi) ----
# Radice/Sezione/Progetto/passi.json. I progetti che stanno direttamente nella radice (quelli vecchi) restano
# lì e compaiono in «Senza sezione»: niente si sposta da solo. Colore e nome stanno solo nella cartella.
SEZIONE_FILE = "sezione.json"
COLORI_SEZIONE = ["#3d6fff", "#22c55e", "#f59e0b", "#ec4899", "#8b5cf6", "#14b8a6", "#ef4444", "#94a3b8"]


def nome_sezione_valido(nome: str):
    """(nome pulito, errore). L'errore è vuoto se il nome va bene."""
    n = pulisci_nome(nome or "")[:60].rstrip()
    if not n or n.startswith("."):
        return "", "Scrivi un nome per la sezione."
    if n.lower() == CARTELLA_BACKUP.lower():
        return "", "Questo nome è riservato ai backup."
    return n, ""


def elenca_sezioni(radice: Path) -> list:
    """Sezioni = cartelle dentro `radice` che non sono progetti né il backup, in ordine alfabetico."""
    try:
        cartelle = [d for d in Path(radice).iterdir() if d.is_dir()]
    except OSError:
        return []
    ok = [d for d in cartelle
          if not d.name.startswith(".") and d.name.lower() != CARTELLA_BACKUP.lower()
          and not (d / "passi.json").is_file()]
    return sorted(ok, key=lambda d: d.name.lower())


def conta_progetti(cartella: Path) -> int:
    try:
        return sum(1 for d in Path(cartella).iterdir() if d.is_dir() and (d / "passi.json").is_file())
    except OSError:
        return 0


def tutti_i_progetti(radice: Path) -> list:
    """I progetti della radice e quelli dentro le sezioni."""
    trovati = elenca_progetti(radice)
    for s in elenca_sezioni(radice):
        trovati += elenca_progetti(s)
    return trovati


def colore_sezione(d: Path) -> str:
    """Colore scelto per la sezione (sezione.json); se manca ne esce uno sempre uguale per quel nome."""
    try:
        c = json.loads((Path(d) / SEZIONE_FILE).read_text(encoding="utf-8")).get("colore")
        if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            return c.lower()
    except Exception:
        pass
    return COLORI_SEZIONE[sum(ord(ch) for ch in Path(d).name) % len(COLORI_SEZIONE)]


def salva_colore_sezione(d: Path, colore: str) -> None:
    try:
        scrivi_json_atomico(Path(d) / SEZIONE_FILE, {"colore": colore})
    except OSError:
        _log.exception("Impossibile salvare il colore della sezione")


def crea_sezione(radice: Path, nome: str, colore: str | None = None) -> Path:
    n, errore = nome_sezione_valido(nome)
    if errore:
        raise ValueError(errore)
    d = Path(radice) / n
    if d.exists():
        raise ValueError("Esiste già una cartella con questo nome.")
    d.mkdir(parents=True)
    salva_colore_sezione(d, colore or COLORI_SEZIONE[len(elenca_sezioni(radice)) % len(COLORI_SEZIONE)])
    return d


def modifica_sezione(d: Path, nuovo_nome: str, colore: str | None = None) -> Path:
    """Cambia nome e/o colore. Restituisce la cartella (col nome nuovo)."""
    d = Path(d)
    n, errore = nome_sezione_valido(nuovo_nome)
    if errore:
        raise ValueError(errore)
    dest = d.with_name(n)
    if dest.name != d.name:
        if dest.exists() and dest.name.lower() != d.name.lower():  # (cambiare solo le maiuscole è permesso)
            raise ValueError("Esiste già una cartella con questo nome.")
        os.rename(d, dest)
    if colore:
        salva_colore_sezione(dest, colore)
    return dest


def elimina_sezione_vuota(d: Path) -> None:
    """Toglie una sezione solo se dentro non c'è niente (a parte il colore): le registrazioni non si perdono."""
    d = Path(d)
    if any(f.name != SEZIONE_FILE for f in d.iterdir()):
        raise ValueError("La sezione non è vuota: sposta prima le registrazioni.")
    try:
        (d / SEZIONE_FILE).unlink()
    except OSError:
        pass
    d.rmdir()


def nome_sezione_di(cartella: Path, radice: Path) -> str:
    """Nome della sezione che contiene il progetto; vuoto se sta direttamente nella cartella dei progetti."""
    c, r = Path(cartella), Path(radice)
    return c.parent.name if c.parent != r and c.parent.parent == r else ""


def segna_sezione(cartella: Path, sezione: str) -> None:
    """Scrive in passi.json da quale sezione viene un progetto (serve al backup per rimetterlo al suo posto)."""
    try:
        f = Path(cartella) / "passi.json"
        dati = json.loads(f.read_text(encoding="utf-8"))
        dati["sezione"] = sezione
        scrivi_json_atomico(f, dati)
    except Exception:
        _log.exception("Impossibile annotare la sezione nel backup")


def sposta_progetto(d: Path, radice: Path, sezione: str = "") -> Path:
    """Sposta la cartella intera del progetto in una sezione ('' = fuori da ogni sezione). I percorsi dentro la
    pagina HTML sono relativi, quindi continuano a funzionare."""
    d, radice = Path(d), Path(radice)
    if sezione and (Path(sezione).name != sezione or sezione in (".", "..")):
        raise ValueError("sezione non valida")
    arrivo = radice / sezione if sezione else radice
    arrivo.mkdir(parents=True, exist_ok=True)
    if arrivo == d.parent:
        return d
    dest = unique_path(arrivo / d.name)
    try:
        os.rename(d, dest)
    except OSError:  # per esempio un file aperto: copio e poi tolgo l'originale
        shutil.copytree(d, dest)
        shutil.rmtree(d, ignore_errors=True)
    try:
        os.utime(dest, None)
    except OSError:
        pass
    return dest


def riassunto_progetto(d: Path):
    """(numero di passi, data di creazione) letti da passi.json, per le liste."""
    try:
        dati = json.loads((Path(d) / "passi.json").read_text(encoding="utf-8"))
        return (sum(1 for st in dati.get("passi", []) if st.get("tipo") != "ripresa"), str(dati.get("creato") or ""))
    except Exception:
        return 0, ""


# ---- cartella «backup cancellati»: niente si perde subito, ma ha un limite ----
CARTELLA_BACKUP = "backup cancellati"
BACKUP_MASSIMO = 10
_GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
_MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
         "settembre", "ottobre", "novembre", "dicembre"]


def data_estesa(dt) -> str:
    return f"{_GIORNI[dt.weekday()]} {dt.day} {_MESI[dt.month - 1]} {dt.year}"


INDICE_BACKUP = "indice.json"
MOTIVI_BACKUP = {"annullata": "Annullata", "ripresa-annullata": "Ripresa annullata", "errore": "Copia di sicurezza"}
_RE_BACKUP = re.compile(r"^(?P<nome>.+?)__(?P<motivo>[a-z-]+)_(?P<data>\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})(?:_\d+)?$")


def dimensione_cartella(d: Path) -> int:
    tot = 0
    for radice, _cartelle, files in os.walk(d):
        for f in files:
            try:
                tot += os.path.getsize(os.path.join(radice, f))
            except OSError:
                pass
    return tot


def info_progetto(d: Path) -> dict:
    """Quello che serve alla scheda di una registrazione: passi, data, qualità, peso, anteprima (prima immagine)."""
    d = Path(d)
    info = {"nome": d.name, "passi": 0, "creato": "", "modalita": "", "vm": False, "peso": 0, "anteprima": None}
    try:
        dati = json.loads((d / "passi.json").read_text(encoding="utf-8"))
        passi = [st for st in dati.get("passi", []) if st.get("tipo") != "ripresa"]
        info.update(passi=len(passi), creato=str(dati.get("creato") or ""), modalita=str(dati.get("modalita") or ""),
                    vm=bool(dati.get("vm")))
        for st in passi:
            img = d / str(st.get("img") or "")
            if st.get("img") and img.is_file():
                info["anteprima"] = img
                break
    except Exception:
        pass
    info["peso"] = dimensione_cartella(d)
    return info


def formatta_dim(n: int) -> str:
    if n < 1024 * 1024:
        return f"{max(1, round(n / 1024))} KB" if n else "0 KB"
    if n < 1024 ** 3:
        return f"{n / 1024 ** 2:.1f} MB".replace(".", ",")
    return f"{n / 1024 ** 3:.2f} GB".replace(".", ",")


def data_breve(iso: str) -> str:
    try:
        dt = datetime.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return "data sconosciuta"
    mese = _MESI[dt.month - 1][:3]
    anno = f" {dt.year}" if dt.year != datetime.datetime.now().year else ""
    return f"{dt.day} {mese}{anno} {dt:%H:%M}"


def _voce_backup(d: Path) -> dict:
    """Riga dell'indice per una cartella di backup (nome, motivo e data si leggono dal nome della cartella)."""
    nome, motivo, quando = d.name, "", None
    m = _RE_BACKUP.match(d.name)
    if m:
        nome, motivo = m.group("nome"), m.group("motivo")
        try:
            quando = datetime.datetime.strptime(m.group("data"), "%Y-%m-%d_%H-%M-%S")
        except ValueError:
            quando = None
    if quando is None:
        try:
            quando = datetime.datetime.fromtimestamp(d.stat().st_mtime)
        except OSError:
            quando = datetime.datetime.now()
    titolo, passi, sezione = "", 0, ""
    try:
        dati = json.loads((d / "passi.json").read_text(encoding="utf-8"))
        titolo = str(dati.get("titolo") or "")
        passi = sum(1 for st in dati.get("passi", []) if st.get("tipo") != "ripresa")
        sezione = str(dati.get("sezione") or "")
    except Exception:
        pass
    return {"cartella": d.name, "progetto": nome, "titolo": titolo or nome, "motivo": motivo, "sezione": sezione,
            "data": quando.isoformat(timespec="seconds"), "passi": passi, "byte": dimensione_cartella(d)}


def _crea_pagina(d: Path) -> None:
    """Scrive l'index.html in una cartella che ha un passi.json ma non la pagina (succede con le riprese annullate)."""
    try:
        dati = json.loads((d / "passi.json").read_text(encoding="utf-8"))
        genera_html(d, dati.get("titolo") or d.name, dati.get("passi", []), dati.get("modalita", ""), dati.get("creato", ""),
                    versione=dati.get("versione"))
    except Exception:
        _log.exception("Impossibile creare la pagina del backup")


def leggi_indice(bk: Path) -> list:
    try:
        dati = json.loads((Path(bk) / INDICE_BACKUP).read_text(encoding="utf-8"))
        return [v for v in dati.get("backup", []) if isinstance(v, dict) and v.get("cartella")]
    except Exception:
        return []


def sincronizza_indice(bk: Path) -> list:
    """Allinea l'indice (indice.json) alle cartelle che ci sono davvero: aggiunge quelle nuove (anche i backup
    vecchi, fatti prima dell'indice), toglie quelle sparite. Restituisce le voci, dalla più recente."""
    bk = Path(bk)
    try:
        cartelle = {d.name: d for d in bk.iterdir() if d.is_dir()}
    except OSError:
        return []
    vecchie = {v["cartella"]: v for v in leggi_indice(bk)}
    voci = []
    cambiato = any(n not in cartelle for n in vecchie)
    for nome, d in cartelle.items():
        v = vecchie.get(nome)
        if v is None:
            cambiato = True
            v = _voce_backup(d)
            if (d / "passi.json").is_file() and not (d / "index.html").is_file():
                _crea_pagina(d)
        voci.append(v)
    voci.sort(key=lambda v: str(v.get("data", "")), reverse=True)
    if cambiato or not (bk / INDICE_BACKUP).is_file():
        try:
            scrivi_json_atomico(bk / INDICE_BACKUP, {"versione": 1, "backup": voci})
        except OSError:
            _log.exception("Impossibile scrivere l'indice dei backup")
    return voci


def pota_backup(bk: Path, massimo: int, tieni=None) -> None:
    """Tiene al massimo `massimo` voci nel backup: elimina le più vecchie (secondo la data nell'indice)."""
    massimo = max(1, int(massimo))
    bk = Path(bk)
    for v in sincronizza_indice(bk)[massimo:]:
        d = bk / v["cartella"]
        if tieni is not None and d == tieni:
            continue
        shutil.rmtree(d, ignore_errors=True)
    sincronizza_indice(bk)


def _cartella_backup(bk: Path, nome: str) -> Path:
    d = Path(bk) / nome
    if not nome or Path(nome).name != nome or not d.is_dir():
        raise ValueError("il backup non esiste più")
    return d


def ripristina_backup(bk: Path, nome: str, radice: Path) -> Path:
    """Rimette un backup tra i progetti (con lo stesso nome, o _2, _3… se esiste già) e lo toglie dal backup."""
    bk = Path(bk)
    src = _cartella_backup(bk, nome)
    voce = next((v for v in sincronizza_indice(bk) if v["cartella"] == nome), None) or _voce_backup(src)
    base = pulisci_nome(voce.get("progetto") or "") or "progetto"
    parziale = voce.get("motivo") == "ripresa-annullata"
    if parziale:
        base += "_ripresa"
    sezione = nome_sezione_valido(voce.get("sezione") or "")[0]  # torna nella sua sezione (se l'hanno tolta, la ricreo)
    arrivo = Path(radice) / sezione if sezione else Path(radice)
    arrivo.mkdir(parents=True, exist_ok=True)
    dest = unique_path(arrivo / base)
    try:
        os.rename(src, dest)
    except OSError:
        shutil.copytree(src, dest)
        shutil.rmtree(src, ignore_errors=True)
    try:
        dati = json.loads((dest / "passi.json").read_text(encoding="utf-8"))
        dati["progetto"] = dest.name
        dati.pop("sezione", None)  # la sezione è dove sta la cartella, non un dato da tenere
        if parziale:
            dati["titolo"] = f"{dati.get('titolo') or dest.name} (passi di una ripresa annullata)"
        scrivi_json_atomico(dest / "passi.json", dati)
        genera_html(dest, dati.get("titolo") or dest.name, dati.get("passi", []),
                    dati.get("modalita", ""), dati.get("creato", ""), versione=dati.get("versione"))
    except Exception:
        _log.exception("Backup ripristinato ma non sono riuscito ad aggiornare la pagina")
    try:
        os.utime(dest, None)  # appare in cima all'elenco dei progetti
    except OSError:
        pass
    sincronizza_indice(bk)
    return dest


def elimina_backup(bk: Path, nome: str) -> None:
    """Elimina per sempre una cartella di backup (non va nel Cestino)."""
    d = _cartella_backup(bk, nome)
    shutil.rmtree(d)
    sincronizza_indice(bk)


def destinazione_backup(radice: Path, nome: str, motivo: str):
    bk = Path(radice) / CARTELLA_BACKUP
    bk.mkdir(parents=True, exist_ok=True)
    marca = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return bk, unique_path(bk / f"{nome}__{motivo}_{marca}")


def sposta_in_backup(cartella: Path, radice: Path, motivo: str, massimo: int) -> Path:
    """Sposta una cartella di progetto nel backup (mai cancellata subito)."""
    cartella = Path(cartella)
    bk, dest = destinazione_backup(radice, cartella.name, motivo)
    sezione = nome_sezione_di(cartella, radice)
    if sezione:
        segna_sezione(cartella, sezione)
    try:
        os.rename(cartella, dest)
    except OSError:  # per esempio un file aperto: copio e poi tolgo l'originale
        shutil.copytree(cartella, dest)
        shutil.rmtree(cartella, ignore_errors=True)
    try:
        os.utime(dest, None)  # la data della voce è quella di oggi: serve a capire quali sono le più vecchie
    except OSError:
        pass
    pota_backup(bk, massimo, tieni=dest)
    return dest


def copia_in_backup(cartella: Path, radice: Path, motivo: str, massimo: int) -> Path:
    """Copia di sicurezza (l'originale resta dov'è): si usa quando qualcosa va storto."""
    cartella = Path(cartella)
    bk, dest = destinazione_backup(radice, cartella.name, motivo)
    shutil.copytree(cartella, dest)
    sezione = nome_sezione_di(cartella, radice)
    if sezione:
        segna_sezione(dest, sezione)
    pota_backup(bk, massimo, tieni=dest)
    return dest


def pulisci_nome(nome: str) -> str:
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome).strip().rstrip(".")
    return nome


# --------------------------------------------------------------------------
# Helper Windows
# --------------------------------------------------------------------------
def finestra_attiva() -> str:
    try:
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
        u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        h = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        return buf.value.strip()
    except Exception:
        return ""


def _pid_finestra(hwnd) -> int:
    try:
        u = ctypes.windll.user32
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        pid = wintypes.DWORD(0)
        u.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def exe_finestra(hwnd) -> str:
    """Nome del programma a cui appartiene la finestra (es. 'chrome.exe'), vuoto se non si riesce a saperlo."""
    if not hwnd:
        return ""
    try:
        pid = _pid_finestra(hwnd)
        if not pid:
            return ""
        k = ctypes.windll.kernel32
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
        k.QueryFullProcessImageNameW.restype = wintypes.BOOL
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                return os.path.basename(buf.value)
        finally:
            k.CloseHandle(h)
    except Exception:
        pass
    return ""


def finestra_primo_piano() -> int:
    try:
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        return int(u.GetForegroundWindow() or 0)
    except Exception:
        return 0


def finestra_sotto_punto(x: int, y: int) -> int:
    """Finestra (di primo livello) che si trova sotto il punto dello schermo."""
    try:
        u = ctypes.windll.user32
        u.WindowFromPoint.argtypes = [wintypes.POINT]
        u.WindowFromPoint.restype = ctypes.c_void_p
        u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        u.GetAncestor.restype = ctypes.c_void_p
        h = u.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not h:
            return 0
        return int(u.GetAncestor(h, 2) or h)  # 2 = GA_ROOT
    except Exception:
        return 0


# Programmi per macchine virtuali: se la modalità «Macchine virtuali» è accesa, per questi programmi lo
# screenshot comprende tutte le loro finestre (finestra principale con barre laterali, finestre di dialogo, menu).
VM_PROGRAMMI = ("vmware.exe", "vmplayer.exe", "virtualboxvm.exe", "virtualbox.exe", "vmconnect.exe")

# Tasti modificatori: nome -> codici virtuali di Windows (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN/VK_RWIN)
VK_MODIFICATORI = {"Ctrl": (0x11,), "Alt": (0x12,), "Maiusc": (0x10,), "Win": (0x5B, 0x5C)}


def modificatori_premuti():
    """Modificatori davvero premuti in questo istante secondo Windows (insieme di nomi), o None se non si può sapere.
    Serve perché alcuni programmi (macchine virtuali, Alt+Tab, Strumento di cattura) «inghiottono» il rilascio
    di un tasto: l'elenco tenuto dal programma resterebbe con Alt o Win attaccato e ogni lettera diventerebbe una scorciatoia."""
    try:
        gk = ctypes.windll.user32.GetAsyncKeyState
        gk.argtypes = [ctypes.c_int]
        gk.restype = ctypes.c_short
        return {nome for nome, vks in VK_MODIFICATORI.items() if any(gk(vk) < 0 for vk in vks)}
    except Exception:
        return None


def cursore_bloccato() -> bool:
    """True se Windows tiene il cursore chiuso in una zona più piccola dello schermo (ClipCursor). Succede quando
    una macchina virtuale «cattura» il mouse (senza gli strumenti della VM): da fuori la posizione del cursore non
    è più quella che vedi dentro la VM, quindi un riquadro disegnato lì sarebbe nel punto sbagliato."""
    try:
        u = ctypes.windll.user32
        r = wintypes.RECT()
        if not u.GetClipCursor(ctypes.byref(r)):
            return False
        larg, alt = u.GetSystemMetrics(78), u.GetSystemMetrics(79)  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
        return larg > 0 and alt > 0 and ((r.right - r.left) < larg - 4 or (r.bottom - r.top) < alt - 4)
    except Exception:
        return False


def rettangolo_programma(pid: int, margine: int = 8):
    """Rettangolo (sinistra, alto, destra, basso) che contiene TUTTE le finestre visibili di un programma:
    la finestra principale con le sue barre laterali, le finestre di dialogo, i menu. Così in uno screenshot
    non si taglia niente. None se non si riesce a calcolarlo."""
    if not pid:
        return None
    trovate = []
    try:
        u = ctypes.windll.user32
        dwm = ctypes.windll.dwmapi
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsIconic.argtypes = [wintypes.HWND]
        proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lp):
            try:
                if _pid_finestra(hwnd) != pid or not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                    return True
                nascosta = wintypes.DWORD(0)  # DWMWA_CLOAKED: finestre «fantasma»
                if dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(nascosta), 4) == 0 and nascosta.value:
                    return True
                r = wintypes.RECT()
                # DWMWA_EXTENDED_FRAME_BOUNDS: il bordo vero, senza l'ombra invisibile di Windows 10/11
                if dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
                    u.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
                if r.right - r.left > 0 and r.bottom - r.top > 0:
                    trovate.append((r.left, r.top, r.right, r.bottom))
            except Exception:
                pass
            return True

        u.EnumWindows(proc(cb), 0)
    except Exception:
        _log.exception("Errore nel calcolo dell'area del programma")
        return None
    if not trovate:
        return None
    return (min(r[0] for r in trovate) - margine, min(r[1] for r in trovate) - margine,
            max(r[2] for r in trovate) + margine, max(r[3] for r in trovate) + margine)


def descrizione_filtro(modo, apps) -> str:
    """«Solo chrome.exe», «Tutto tranne 2 programmi»… Vuoto se si registra tutto."""
    apps = sorted(apps or [])
    if modo not in ("solo", "tranne") or not apps:
        return ""
    quanti = apps[0] if len(apps) == 1 else f"{len(apps)} programmi"
    return f"Solo {quanti}" if modo == "solo" else f"Tutto tranne {quanti}"


def elenca_app() -> list:
    """Programmi con una finestra aperta: [(nome_exe, titolo_di_una_finestra)], in ordine alfabetico.
    Esclude questo programma, le finestre nascoste e quelle di servizio."""
    trovati = {}
    try:
        u = ctypes.windll.user32
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        miei = os.getpid()
        dwm = ctypes.windll.dwmapi

        def cb(hwnd, _lp):
            try:
                if not u.IsWindowVisible(hwnd):
                    return True
                n = u.GetWindowTextLengthW(hwnd)
                if n <= 0:
                    return True
                nascosta = wintypes.DWORD(0)  # DWMWA_CLOAKED: finestre «fantasma» (altri desktop, app sospese)
                if dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(nascosta), 4) == 0 and nascosta.value:
                    return True
                stile = u.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
                if stile & 0x80 and not stile & 0x40000:  # finestra strumenti, non nella barra delle applicazioni
                    return True
                if _pid_finestra(hwnd) == miei:
                    return True
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, buf, n + 1)
                titolo = buf.value.strip()
                exe = exe_finestra(hwnd)
                if not exe or titolo == "Program Manager" or exe.lower() == "textinputhost.exe":
                    return True
                trovati.setdefault(exe.lower(), (exe, titolo))
            except Exception:
                pass
            return True

        u.EnumWindows(proc(cb), 0)
    except Exception:
        _log.exception("Errore nell'elenco dei programmi aperti")
    return sorted(trovati.values(), key=lambda v: v[0].lower())


def nascondi_da_cattura(hwnd: int, nascondi: bool = True) -> bool:
    """Esclude la finestra dagli screenshot (Windows 10 versione 2004 o successive)."""
    try:
        u = ctypes.windll.user32
        u.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        u.SetWindowDisplayAffinity.restype = wintypes.BOOL
        return bool(u.SetWindowDisplayAffinity(wintypes.HWND(hwnd), 0x11 if nascondi else 0))
    except Exception:
        return False


def rettangolo_finestra(hwnd: int):
    try:
        r = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return (0, 0, 0, 0)


def hwnd_finestra(widget) -> int:
    """Finestra di primo livello (quella vera di Windows) di un widget Tk."""
    try:
        u = ctypes.windll.user32
        u.GetAncestor.restype = ctypes.c_void_p
        u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        h = int(widget.winfo_id())
        return int(u.GetAncestor(h, 2) or h)  # 2 = GA_ROOT
    except Exception:
        return 0


def nascosta_da_cattura(hwnd: int) -> bool:
    """Controlla che Windows abbia davvero escluso la finestra dagli screenshot."""
    try:
        u = ctypes.windll.user32
        u.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowDisplayAffinity.restype = wintypes.BOOL
        v = wintypes.DWORD(0)
        return bool(u.GetWindowDisplayAffinity(wintypes.HWND(hwnd), ctypes.byref(v))) and v.value == 0x11
    except Exception:
        return False


def colora_titolo(hwnd: int, sfondo, testo, scuro: bool) -> None:
    """Barra del titolo di Windows nello stesso colore dell'app (Windows 11; su Windows 10 almeno scura)."""
    try:
        dwm = ctypes.windll.dwmapi

        def attr(n, v):
            val = ctypes.c_int(v)
            return dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), n, ctypes.byref(val), 4)

        if attr(20, 1 if scuro else 0) != 0:   # DWMWA_USE_IMMERSIVE_DARK_MODE
            attr(19, 1 if scuro else 0)        # versione vecchia di Windows 10
        rgb = lambda c: c[0] | (c[1] << 8) | (c[2] << 16)
        attr(35, rgb(sfondo))  # colore della barra del titolo
        attr(34, rgb(sfondo))  # colore del bordo
        attr(36, rgb(testo))   # colore del testo
    except Exception:
        pass


def arrotonda_finestra(hwnd: int, w: int, h: int, diametro: int) -> None:
    """Angoli arrotondati per la barra senza cornice (senza trasparenza, quindi resta nascondibile agli screenshot)."""
    try:
        g, u = ctypes.windll.gdi32, ctypes.windll.user32
        g.CreateRoundRectRgn.restype = ctypes.c_void_p
        g.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
        u.SetWindowRgn.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
        u.SetWindowRgn(wintypes.HWND(hwnd), g.CreateRoundRectRgn(0, 0, w + 1, h + 1, diametro, diametro), True)
    except Exception:
        pass


def togli_arrotondamento(hwnd: int) -> None:
    try:
        u = ctypes.windll.user32
        u.SetWindowRgn.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
        u.SetWindowRgn(wintypes.HWND(hwnd), None, True)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Nomi tasti
# --------------------------------------------------------------------------
NOMI_TASTI = {
    Key.enter: "Invio", Key.tab: "Tab", Key.esc: "Esc", Key.backspace: "Backspace",
    Key.delete: "Canc", Key.space: "Spazio", Key.up: "Freccia su", Key.down: "Freccia giù",
    Key.left: "Freccia sinistra", Key.right: "Freccia destra", Key.home: "Home",
    Key.end: "Fine", Key.page_up: "Pag su", Key.page_down: "Pag giù",
    Key.insert: "Ins", Key.print_screen: "Stamp",
}
TASTI_IGNORATI = {Key.caps_lock, Key.num_lock, Key.scroll_lock, Key.menu}


def gruppo_modificatore(key):
    if key in (Key.ctrl, Key.ctrl_l, Key.ctrl_r):
        return "Ctrl"
    if key in (Key.alt, Key.alt_l, Key.alt_r):
        return "Alt"
    if key == Key.alt_gr:
        return "AltGr"
    if key in (Key.shift, Key.shift_l, Key.shift_r):
        return "Maiusc"
    if key in (Key.cmd, Key.cmd_l, Key.cmd_r):
        return "Win"
    return None


def nome_tasto(key) -> str:
    if isinstance(key, keyboard.KeyCode):
        vk = getattr(key, "vk", None)
        if vk and (48 <= vk <= 57 or 65 <= vk <= 90):
            return chr(vk)
        ch = key.char
        if ch and ch.isprintable():
            return ch.upper()
        return f"tasto {vk}" if vk else "?"
    if key in NOMI_TASTI:
        return NOMI_TASTI[key]
    nome = getattr(key, "name", str(key))
    return nome.replace("_", " ").upper() if re.fullmatch(r"f\d+", nome) else nome.replace("_", " ").title()


# --------------------------------------------------------------------------
# Registratore
# --------------------------------------------------------------------------
# ---- una sola istanza alla volta ----
_MUTEX = None
_EVENTO = None


def _istanza_unica() -> bool:
    """True se questa è la prima istanza. Se ce n'è già un'altra aperta, le chiede di riportarsi
    in primo piano, mostra un avviso e restituisce False (il programma deve chiudersi)."""
    global _MUTEX, _EVENTO
    try:
        imposta_lingua(carica_config().get("lingua") or lingua_sistema())
    except Exception:
        pass
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k.CreateEventW.restype = ctypes.c_void_p
        k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        k.SetEvent.argtypes = [ctypes.c_void_p]
        _MUTEX = k.CreateMutexW(None, False, "Local\\RegistratoreAzioni.IstanzaUnica")
        gia_aperto = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
        _EVENTO = k.CreateEventW(None, False, False, "Local\\RegistratoreAzioni.MostraFinestra")
        if not gia_aperto:
            return True
        if _EVENTO:
            k.SetEvent(_EVENTO)
        ctypes.windll.user32.MessageBoxW(
            0, tr(f"{APP} è già aperto: l'ho riportato in primo piano.") + "\n\n"
               + tr("Se non lo vedi, controlla la barra delle applicazioni."),
            APP, 0x40 | 0x40000)  # icona info + sempre in primo piano
        return False
    except Exception:
        return True  # nel dubbio il programma si avvia lo stesso



def soglia_da_sens(s) -> float:
    """Sensibilità 1-10 -> quota di punti che deve cambiare perché lo schermo conti come «cambiato».
    5 è il valore di sempre (1,5%); ogni punto in più dimezza la soglia ogni 1,5 gradini."""
    s = _limita(s, 1, 10, 5)
    return 0.015 * 2 ** ((5 - s) / 1.5)


class DetectoreCambi:
    """Dice quando lo schermo di una macchina virtuale è cambiato (e si è fermato).
    Serve perché, quando la macchina virtuale «prende» tastiera e mouse, Windows non fa più arrivare i clic
    al registratore: allora si guarda lo schermo. Riceve una miniatura in grigi a ogni giro."""
    SOGLIA = 0.015     # quota di punti cambiati sopra la quale lo schermo conta come «cambiato»
    DIFF = 28          # di quanto deve cambiare un punto (0-255)

    def __init__(self, stabile=0.7, massimo=5.0, pausa=1.5):
        self.stabile, self.massimo, self.pausa = stabile, massimo, pausa
        self.soglia = self.SOGLIA   # cambiabile mentre registra (slider della sensibilità)
        self.inizio = 0.0   # quando è cominciato l'ultimo cambiamento
        self.ultimo = -1e9
        self.serie = 0      # passi di fila a poca distanza: se lo schermo non smette mai di cambiare si rallenta
        self.reset()

    def reset(self):
        self.base = None
        self.prec = None
        self.in_cambio = None
        self.fermo_da = 0.0

    @classmethod
    def differenza(cls, a, b) -> float:
        d = ImageChops.difference(a, b).point(lambda v: 255 if v > cls.DIFF else 0)
        return d.histogram()[255] / float(a.width * a.height)

    def passo(self, imp, ora) -> bool:
        """True = lo schermo è cambiato e ora è fermo: va fatto un passo."""
        if self.base is None or self.base.size != imp.size:
            self.base = imp
            self.in_cambio = None
            return False
        if self.in_cambio is None:
            if self.differenza(imp, self.base) >= self.soglia:
                self.in_cambio, self.prec, self.fermo_da = ora, imp, ora
            return False
        if self.differenza(imp, self.prec) >= self.soglia / 4:  # si muove ancora: aspetto
            self.prec, self.fermo_da = imp, ora
        fermo = ora - self.fermo_da >= self.stabile
        pausa = min(8.0, self.pausa * (1 + self.serie))
        if (fermo or ora - self.in_cambio >= self.massimo) and ora - self.ultimo >= pausa:
            self.serie = self.serie + 1 if ora - self.ultimo < 8.0 else 0
            self.inizio, self.ultimo = self.in_cambio, ora
            self.base, self.in_cambio = imp, None
            return True
        return False


class Registratore:
    def __init__(self, cartella: Path, nome_modo: str, modo: dict, cfg: dict, esistente: dict | None = None,
                 filtro: dict | None = None, vm: bool = False):
        self.dir = Path(cartella)
        # filtro: {"modo": "tutto" | "solo" | "tranne", "app": ["chrome.exe", ...]}
        #   solo   = si registrano solo questi programmi; tranne = si registra tutto fuori da questi
        filtro = filtro or {}
        self.modo_filtro = filtro.get("modo") if filtro.get("modo") in ("solo", "tranne") else "tutto"
        self.apps_filtro = {str(a).lower() for a in filtro.get("app", ()) if a}
        self.sens_vm = _limita(cfg.get("vm_sensib"), 1, 10, 5)   # sensibilità dell'osservatore (si cambia dalla barretta)
        self.vm = bool(vm)          # modalità macchine virtuali: screenshot della finestra del programma, intera
        self.nome_modo = nome_modo
        self.modo = modo
        self.cfg = cfg
        self.steps = []
        self.errori = []
        self.q = queue.Queue()
        self.ui_events = queue.Queue()
        self.running = False
        self.paused = False
        self.lock = threading.Lock()
        self.buf = ""
        self.timer = None
        self.mods = set()
        self.mod_t = {}             # quando è stato premuto ogni modificatore (serve a non buttarlo se appena rilasciato)
        self.press = None
        self.last_click = None
        self.last_special = (None, 0.0)
        self.own_rect = (0, 0, 0, 0)
        self.ultimo_scroll = 0.0
        self.ultimo_box = None
        self.maschera_barra = False  # True se Windows non nasconde la barra: la copro io negli screenshot
        self.sonda_barra = None      # ((x, y), ...) punti dello schermo dove la barra ha un colore tutto suo, e quel colore
        self.barra_vista = 0         # quante volte la barra è comparsa in uno screenshot nonostante «Nascondi barra»
        self.mouse_ctl = mouse.Controller()
        self.contatore = 0
        self.creato = datetime.datetime.now().isoformat(timespec="seconds")
        self.versione = VERSION     # versione del programma che ha registrato (in una ripresa: anche quelle precedenti)
        self.k_pausa = getattr(Key, str(cfg.get("tasto_pausa", "f10")).lower(), Key.f10)
        self.k_fine = getattr(Key, str(cfg.get("tasto_fine", "f9")).lower(), Key.f9)
        self.pausa_dig = float(cfg.get("pausa_digitazione_sec", 1.2))
        self.listeners = []
        self.worker = None
        self.osservatore = None     # thread che guarda lo schermo della macchina virtuale
        self.t_ultimo_input = 0.0   # quando è stato registrato l'ultimo clic/tasto
        self.titolo = None          # None = il titolo è il nome della cartella
        self.steps_prima = None     # passi che c'erano prima di questa ripresa (None = registrazione nuova)
        self.immagini_prima = set()
        if esistente:  # si riprende un progetto già registrato: si continua a numerare da dove era
            self.steps = list(esistente.get("passi", []))
            self.creato = esistente.get("creato") or self.creato
            vecchia = esistente.get("versione")
            if not vecchia:
                self.versione = f"{VERSION} (ripresa)"
            elif vecchia != VERSION and VERSION not in str(vecchia).split(", "):
                self.versione = f"{vecchia}, {VERSION}"
            else:
                self.versione = vecchia
            tit = esistente.get("titolo")
            self.titolo = tit if tit and tit != self.dir.name else None
            self.steps_prima = json.loads(json.dumps(self.steps))
            try:
                self.immagini_prima = {f.name for f in (self.dir / "immagini").iterdir()}
            except OSError:
                pass
            numeri = [int(m.group(1)) for nome in self.immagini_prima if (m := re.match(r"(\d+)", nome))]
            self.contatore = max(numeri, default=0)

    @property
    def ripresa(self) -> bool:
        return self.steps_prima is not None

    @staticmethod
    def _conta_reali(steps) -> int:
        return sum(1 for s in steps if s.get("tipo") != "ripresa")

    @property
    def n_passi(self) -> int:
        """Passi veri (i segnaposto «ripresa» non contano)."""
        return self._conta_reali(self.steps)

    @property
    def n_nuovi(self) -> int:
        """Passi registrati in questa sessione (in una ripresa: solo quelli nuovi)."""
        return self.n_passi - (self._conta_reali(self.steps_prima) if self.ripresa else 0)

    def _segnaposto_ripresa(self) -> dict:
        ora = datetime.datetime.now()
        return {"n": None, "tipo": "ripresa", "az": "ripresa",
                "testo": f"Registrazione ripresa · {data_estesa(ora)}, ore {ora:%H:%M}",
                "finestra": "", "ora": ora.strftime("%H:%M:%S"), "img": ""}

    def togli_ripresa_vuota(self):
        """Se dopo l'ultima ripresa non è stato registrato niente, il segnaposto non serve."""
        while self.steps and self.steps[-1].get("tipo") == "ripresa":
            self.steps.pop()

    def annulla_ripresa(self, radice: Path, massimo: int):
        """Toglie i passi di questa ripresa: il progetto torna com'era. I passi tolti vanno nel backup."""
        nuovi = self.steps[len(self.steps_prima):]
        nuovi_file = sorted(f.name for f in (self.dir / "immagini").iterdir() if f.name not in self.immagini_prima)
        dest = None
        if nuovi_file or self._conta_reali(nuovi):
            bk, dest = destinazione_backup(radice, self.dir.name, "ripresa-annullata")
            (dest / "immagini").mkdir(parents=True)
            for nome in nuovi_file:
                shutil.move(str(self.dir / "immagini" / nome), str(dest / "immagini" / nome))
            dati_bk = {"progetto": self.dir.name, "titolo": self.titolo or self.dir.name, "creato": self.creato,
                       "modalita": self.nome_modo, "versione": self.versione, "passi": nuovi}
            sezione = nome_sezione_di(self.dir, radice)
            if sezione:
                dati_bk["sezione"] = sezione
            scrivi_json_atomico(dest / "passi.json", dati_bk)
            pota_backup(bk, massimo, tieni=dest)
        self.steps = json.loads(json.dumps(self.steps_prima))
        self._salva_json()
        self.scrivi_html()
        return dest

    # ---- ciclo di vita ----
    def avvia(self):
        (self.dir / "immagini").mkdir(parents=True, exist_ok=True)
        if self.ripresa:
            self.steps.append(self._segnaposto_ripresa())  # segna quando e in che giorno è ripresa
        self.running = True
        self.worker = threading.Thread(target=self._worker, daemon=True)
        self.worker.start()
        if self.vm and self.cfg.get("vm_osserva", True):
            self.osservatore = threading.Thread(target=self._osserva_vm, daemon=True)
            self.osservatore.start()
        self.listeners = [
            mouse.Listener(on_click=self._on_click, on_scroll=self._on_scroll),
            keyboard.Listener(on_press=self._on_press, on_release=self._on_release),
        ]
        for l in self.listeners:
            l.daemon = True
            l.start()
        self._salva_json()

    def ferma(self):
        self.running = False
        for l in self.listeners:
            try:
                l.stop()
            except Exception:
                pass
        self._flush_typing()
        self.q.join()
        self.q.put(None)
        if self.osservatore:
            self.osservatore.join(timeout=2)
        if self.worker:
            self.worker.join(timeout=5)
        self._salva_json()

    def alterna_pausa(self):
        self._flush_typing()
        self.paused = not self.paused
        self.press = None
        return self.paused

    def sospendi(self):
        """Pausa e attende che i passi in coda siano salvati (serve alla schermata di fine)."""
        self._flush_typing()
        self.paused = True
        self.press = None
        self.q.join()

    def riprendi(self):
        self.paused = False
        self.press = None
        self.mods.clear()  # durante la pausa un rilascio può essere sfuggito: si riparte da quello che Windows dice ora

    def _app_ok(self, x=None, y=None) -> bool:
        """True se l'azione va registrata. Senza filtro è sempre vero; con il filtro conta la finestra
        sotto il mouse (clic) o quella in primo piano (tastiera). «solo»: solo i programmi scelti;
        «tranne»: tutto fuori dai programmi scelti."""
        if self.modo_filtro == "tutto" or not self.apps_filtro:
            return True
        hwnd = finestra_sotto_punto(x, y) if x is not None else finestra_primo_piano()
        scelto = exe_finestra(hwnd).lower() in self.apps_filtro
        return scelto if self.modo_filtro == "solo" else not scelto

    def descr_filtro(self) -> str:
        return descrizione_filtro(self.modo_filtro, self.apps_filtro)

    def _pid_vm(self, hwnd) -> int:
        """Identificativo del processo se la finestra è di un programma per macchine virtuali, altrimenti 0."""
        if not hwnd:
            return 0
        return _pid_finestra(hwnd) if exe_finestra(hwnd).lower() in VM_PROGRAMMI else 0

    def _regione_vm(self, sct, pid):
        """Zona dello schermo da fotografare in modalità macchine virtuali: l'insieme di tutte le finestre del
        programma (con barre laterali e finestre di dialogo), limitato allo schermo. None = si usa lo schermo intero."""
        r = rettangolo_programma(pid)
        if not r:
            return None
        d = sct.monitors[0]  # l'insieme di tutti gli schermi
        sx, sy = max(r[0], d["left"]), max(r[1], d["top"])
        dx, dy = min(r[2], d["left"] + d["width"]), min(r[3], d["top"] + d["height"])
        if dx - sx < 320 or dy - sy < 240:
            return None
        return {"left": sx, "top": sy, "width": dx - sx, "height": dy - sy}

    def _sincronizza_modificatori(self):
        """Allinea l'elenco dei modificatori premuti con quello che Windows dice adesso. Toglie quelli rimasti
        «attaccati» (rilascio inghiottito da una macchina virtuale, da Alt+Tab, dallo Strumento di cattura)
        e aggiunge quelli premuti di cui non è arrivato l'evento."""
        reali = modificatori_premuti()
        if reali is None:
            return
        ora = time.time()
        for g in list(self.mods):
            base = "Alt" if g == "AltGr" else g
            if base not in reali and ora - self.mod_t.get(g, 0.0) > 0.15:  # 0,15 s: non butto un tasto appena rilasciato
                self.mods.discard(g)
        for g in reali:
            if g not in self.mods:
                self.mods.add(g)
                self.mod_t[g] = ora

    # ---- mouse ----
    def _on_scroll(self, x, y, dx, dy):
        # La rotellina non crea passi, ma sposta la pagina: ricordo quando e' successo
        self.ultimo_scroll = time.time()

    def _dentro_finestra(self, x, y):
        l, t, r, b = self.own_rect
        return l <= x < r and t <= y < b

    def _on_click(self, x, y, button, pressed):
        if not self.running or self.paused:
            return
        if self._dentro_finestra(x, y):
            self.press = None
            return
        now = time.time()
        if pressed:
            if not self._app_ok(x, y):  # clic su un altro programma: lo ignoro (e ignoro anche il rilascio)
                self.press = None
                return
            vm_pid = self._pid_vm(finestra_sotto_punto(x, y)) if self.vm else 0
            catturato = bool(self.vm and cursore_bloccato())  # la VM ha il mouse: la posizione del cursore non vale
            self.press = (x, y, now, button, vm_pid, catturato)
            self._flush_typing()
            nome = {Button.left: "sinistro", Button.right: "destro",
                    Button.middle: "centrale"}.get(button, "extra")
            lc = self.last_click
            if (lc and now - lc[0] < 0.45 and button == lc[3]
                    and abs(x - lc[1]) < 8 and abs(y - lc[2]) < 8):
                self.q.put({"kind": "doppio"})
                self.last_click = None
            else:
                self.q.put({"kind": "click", "x": x, "y": y, "button": nome, "t": now, "vm_pid": vm_pid,
                            "catturato": catturato})
                self.last_click = (now, x, y, button)
        else:
            p, self.press = self.press, None
            if p and math.hypot(x - p[0], y - p[1]) > 25:
                self.q.put({"kind": "drag", "x": p[0], "y": p[1], "x2": x, "y2": y, "t": p[2], "vm_pid": p[4],
                            "catturato": p[5]})

    # ---- tastiera ----
    def _on_release(self, key):
        g = gruppo_modificatore(key)
        if g:
            self.mods.discard(g)

    def _on_press(self, key):
        if key == self.k_fine:
            self.ui_events.put("fine")
            return
        if key == self.k_pausa:
            self.ui_events.put("pausa")
            return
        g = gruppo_modificatore(key)
        if g:
            self.mods.add(g)
            self.mod_t[g] = time.time()
            return
        if not self.running or self.paused or key in TASTI_IGNORATI:
            return
        if not self._app_ok():  # sto scrivendo in un altro programma
            return

        self._sincronizza_modificatori()  # niente Alt/Win «attaccati»: conta quello che Windows dice adesso
        mods = self.mods
        altgr_like = "AltGr" in mods or ("Ctrl" in mods and "Alt" in mods)
        char = getattr(key, "char", None)

        # Scorciatoie (Ctrl+S, Alt+Tab, Win+D ...)
        if ("Ctrl" in mods or "Alt" in mods or "Win" in mods) and not (altgr_like and char and char.isprintable()):
            self._flush_typing()
            parti = [m for m in ("Ctrl", "Alt", "Maiusc", "Win") if m in mods]
            testo = "+".join(parti + [nome_tasto(key)])
            self._special(f"Scorciatoia {testo}", ("combo", testo))
            return

        # Testo normale
        if char is not None and char.isprintable():
            self._aggiungi_testo(char if self.cfg.get("registra_testo_digitato", True) else "•")
            return
        if key == Key.space:
            self._aggiungi_testo(" ")
            return
        if key == Key.backspace:
            with self.lock:
                if self.buf:
                    self.buf = self.buf[:-1]
                    self._arma_timer()
                    return
        if key in (Key.enter, Key.tab):
            self._flush_typing(finale=NOMI_TASTI[key])
            return
        self._flush_typing()
        self._special(f"Premuto {nome_tasto(key)}", ("tasto", nome_tasto(key)))

    def _aggiungi_testo(self, ch):
        with self.lock:
            self.buf += ch
            self._arma_timer()

    def _arma_timer(self):
        # va chiamata con self.lock preso (o da chi non ne ha bisogno)
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(self.pausa_dig, self._flush_typing)
        self.timer.daemon = True
        self.timer.start()

    def _flush_typing(self, finale=None):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            testo, self.buf = self.buf, ""
        if not testo and not finale:
            return
        if testo and finale:
            desc = f"Digitato «{testo}» e premuto {finale}"
        elif testo:
            desc = f"Digitato «{testo}»"
        else:
            self._special(f"Premuto {finale}", ("fin", finale))
            return
        self.q.put({"kind": "tasto", "testo": desc})

    def _special(self, desc, ident):
        now = time.time()
        prec, t = self.last_special
        self.last_special = (ident, now)
        if ident == prec and now - t < 0.6:
            return  # tasto tenuto premuto: niente raffica di foto
        self.q.put({"kind": "tasto", "testo": desc})

    # ---- macchine virtuali: si guarda lo schermo ----
    def _osserva_vm(self):
        """Modalità avanzata: ogni mezzo secondo guarda lo schermo (o la finestra della macchina virtuale, se è
        quella in primo piano). Quando cambia e poi si ferma salva un passo «Schermata cambiata». Non dipende da
        tastiera e mouse: funziona anche quando la macchina virtuale li ha «presi» e i clic non arrivano, o quando
        il computer fa le cose da solo."""
        det = DetectoreCambi()
        chiave_prec = None
        avvisato = False
        try:
            sct = mss.mss()
        except Exception:
            _log.exception("Osservatore schermo: non riesco ad aprire lo schermo")
            return
        di_fila = 0
        try:
            while self.running:
                time.sleep(0.35)
                try:
                    if self.paused or not self._app_ok():
                        det.reset()
                        continue
                    pid = self._pid_vm(finestra_primo_piano())
                    mons = sct.monitors
                    reg = self._regione_vm(sct, pid) if pid else None
                    if not reg:
                        mx, my = self.mouse_ctl.position
                        reg = mons[1] if len(mons) > 1 else mons[0]
                        for m in mons[1:]:
                            if m["left"] <= mx < m["left"] + m["width"] and m["top"] <= my < m["top"] + m["height"]:
                                reg = m
                                break
                    chiave = (pid, reg["left"], reg["top"], reg["width"], reg["height"])
                    if chiave != chiave_prec:
                        det.reset()
                        chiave_prec = chiave
                    shot = sct.grab(reg)
                    imp = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                    imp = imp.resize((160, 90), Image.Resampling.BOX).convert("L")
                    if any(self.own_rect):  # la barretta (con il tempo che scorre) non deve contare come cambiamento
                        l, t, r_, b_ = self.own_rect
                        sx, sy = 160.0 / max(1, reg["width"]), 90.0 / max(1, reg["height"])
                        ImageDraw.Draw(imp).rectangle([(l - reg["left"]) * sx - 1, (t - reg["top"]) * sy - 1,
                                                       (r_ - reg["left"]) * sx + 1, (b_ - reg["top"]) * sy + 1],
                                                      fill=128)
                    det.soglia = soglia_da_sens(getattr(self, "sens_vm", 5))
                    if det.passo(imp, time.time()):
                        if self.t_ultimo_input >= det.inizio - 1.5:
                            continue  # c'è già un passo per clic/tasto: non ne faccio un altro per lo stesso cambio
                        self.q.put({"kind": "schermo", "vm_pid": pid})
                    di_fila = 0
                except mss.exception.ScreenShotError as e:
                    # Succede quando Windows non lascia leggere lo schermo per un momento (blocco schermo, richiesta
                    # di permessi, cambio di risoluzione): passa da solo. Non è un errore del programma.
                    di_fila += 1
                    det.reset()
                    if di_fila == 1:
                        _log.warning("Osservatore schermo: lettura dello schermo non riuscita (%s), riprovo", e)
                    if di_fila % 5 == 0:   # se dura, si riapre la lettura dello schermo
                        try:
                            sct.close()
                            sct = mss.mss()
                        except Exception:
                            pass
                    time.sleep(1.0)
                except Exception:
                    if not avvisato:
                        avvisato = True
                        _log.exception("Errore nell'osservatore dello schermo")
        finally:
            try:
                sct.close()
            except Exception:
                pass

    # ---- thread che cattura e salva ----
    def _worker(self):
        with mss.mss() as sct:
            while True:
                ev = self.q.get()
                try:
                    if ev is None:
                        return
                    self._elabora(sct, ev)
                except Exception as e:  # un errore non deve fermare la registrazione
                    self.errori.append(repr(e))
                    _log.exception("Errore nel salvataggio di un passo")
                finally:
                    self.q.task_done()

    def _elabora(self, sct, ev):
        kind = ev["kind"]
        if kind == "doppio":
            self._segna_doppio()
            return
        if kind == "elimina":
            self._elimina_passo(ev["img"])
            return

        if kind in ("click", "drag", "tasto"):
            self.t_ultimo_input = time.time()
        finestra = finestra_attiva()
        if kind in ("click", "drag"):
            px, py = ev["x"], ev["y"]
        else:
            px, py = self.mouse_ctl.position
        mons = sct.monitors
        mon = mons[1] if len(mons) > 1 else mons[0]
        for m in mons[1:]:
            if m["left"] <= px < m["left"] + m["width"] and m["top"] <= py < m["top"] + m["height"]:
                mon = m
                break
        if self.vm and self.cfg.get("vm_ritaglia", True):
            # Macchine virtuali: tutta la finestra del programma (barre laterali, finestre di dialogo e menu compresi)
            pid = ev.get("vm_pid", 0) if kind in ("click", "drag", "schermo") else self._pid_vm(finestra_primo_piano())
            if not pid and ev.get("catturato"):
                pid = self._pid_vm(finestra_primo_piano())  # mouse in mano alla VM: conta la finestra in primo piano
            regione = self._regione_vm(sct, pid) if pid else None
            if regione:
                mon = regione

        shot = sct.grab(mon)
        barra_in_foto = self._barra_visibile(shot, mon)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        scala = float(self.modo.get("scala", 1.0))
        if scala < 0.999:
            img = img.resize((max(1, int(img.width * scala)), max(1, int(img.height * scala))),
                             Image.Resampling.LANCZOS)

        if (self.maschera_barra or barra_in_foto) and any(self.own_rect):
            l, t, r_, b_ = self.own_rect
            ImageDraw.Draw(img).rectangle([(l - mon["left"]) * scala, (t - mon["top"]) * scala,
                                           (r_ - mon["left"]) * scala, (b_ - mon["top"]) * scala], fill=(22, 31, 45))

        spessore = max(3, round(4 * max(scala, 0.5)))
        raggio = max(16, int(38 * scala))
        d = ImageDraw.Draw(img)

        def a_img(x, y):
            return ((x - mon["left"]) * scala, (y - mon["top"]) * scala)

        # Se dopo il clic c'e' stata una rotellina, la pagina si e' spostata:
        # il riquadro cadrebbe nel punto sbagliato, quindi non lo disegno.
        spostata = kind in ("click", "drag") and (self.ultimo_scroll > ev.get("t", 0) or bool(ev.get("catturato")))
        box = None
        dentro_vm = " dentro la macchina virtuale" if ev.get("catturato") else ""

        if kind == "click":
            az = ev["button"] if ev["button"] in AZIONI else "centrale"
            colore = AZIONI[az][1]
            testo = f"Clic {ev['button']}{dentro_vm}"
            if not spostata:
                cx, cy = a_img(px, py)
                d.rectangle([cx - raggio, cy - raggio, cx + raggio, cy + raggio], outline=colore, width=spessore)
                box = (cx, cy)
        elif kind == "drag":
            az = "drag"
            colore = AZIONI[az][1]
            testo = "Trascinamento (dal quadratino piccolo al riquadro grande)" if not dentro_vm else \
                f"Trascinamento{dentro_vm}"
            if not spostata:
                sx, sy = a_img(ev["x"], ev["y"])
                ex, ey = a_img(ev["x2"], ev["y2"])
                d.line([sx, sy, ex, ey], fill=colore, width=spessore)
                d.rectangle([sx - raggio // 2, sy - raggio // 2, sx + raggio // 2, sy + raggio // 2],
                            outline=colore, width=spessore)
                d.rectangle([ex - raggio, ey - raggio, ex + raggio, ey + raggio], outline=colore, width=spessore)
        elif kind == "schermo":
            az = "schermo"
            testo = "Schermata cambiata"
        else:
            az = "tasto"
            testo = ev["testo"]
            # Per la tastiera non c'e' un punto da cerchiare: nessuna cornice sullo screenshot
            # (il testo digitato e il colore verde acqua stanno sul numero del passo, nella pagina HTML)

        fmt = str(self.modo.get("formato", "JPEG")).upper()
        q = int(self.modo.get("qualita", 65))
        sub444 = bool(self.modo.get("sub444", False))
        ext = {"JPEG": ".jpg", "MOZJPEG": ".jpg", "WEBP": ".webp", "PNG": ".png"}.get(fmt, ".jpg")
        if fmt not in ("JPEG", "MOZJPEG", "WEBP", "PNG"):
            fmt = "JPEG"

        while True:
            self.contatore += 1
            path = self.dir / "immagini" / f"{self.contatore:04d}{ext}"
            if not path.exists():
                break
        dati, fmt_usato = codifica_immagine(img, fmt, q, sub444)  # prima comprimo, poi scrivo: niente file a meta'
        with open(path, "xb") as f:  # "x" = mai sovrascrivere
            f.write(dati)

        step = {
            "n": self.n_passi + 1,
            "tipo": kind,
            "az": az,
            "testo": testo,
            "finestra": finestra,
            "ora": datetime.datetime.now().strftime("%H:%M:%S"),
            "img": f"immagini/{path.name}",
        }
        self.steps.append(step)
        # Tengo in memoria l'immagine non ancora compressa: se arriva il secondo clic del doppio clic
        # disegno il secondo riquadro su questa e comprimo una volta sola (niente doppia perdita di qualita').
        self.ultimo_box = ({"step": step, "path": path, "fmt": fmt, "q": q, "sub444": sub444, "box": box,
                            "raggio": raggio, "spessore": spessore, "img": img} if kind == "click" else None)
        self._salva_json()
        if self.n_passi % 5 == 0:
            self.scrivi_html()

    def _barra_visibile(self, shot, mon) -> bool:
        """True se nello screenshot appena fatto si vede la barretta del registratore. Windows dovrebbe nasconderla
        (Nascondi barra = Sì) ma con alcune schede video o programmi non lo fa: lo controllo guardando se in tre
        punti dello schermo c'è proprio il colore della barra. In quel caso la copro io (solo in questo screenshot)."""
        sonda = self.sonda_barra
        if not sonda or not self.cfg.get("nascondi_barra", True) or not any(self.own_rect):
            return False
        try:
            (punti, colore) = sonda
            visti = 0
            for (x, y) in punti:
                dx, dy = int(x - mon["left"]), int(y - mon["top"])
                if 0 <= dx < shot.width and 0 <= dy < shot.height:
                    r, g, b = shot.pixel(dx, dy)
                    if abs(r - colore[0]) <= 6 and abs(g - colore[1]) <= 6 and abs(b - colore[2]) <= 6:
                        visti += 1
            if visti == len(punti) and visti:
                self.barra_vista += 1
                if self.barra_vista == 1:
                    _log.warning("La barra compare negli screenshot nonostante «Nascondi barra»: la copro")
                return True
        except Exception:
            _log.exception("Errore nel controllo della barra negli screenshot")
        return False

    def _segna_doppio(self):
        """Il secondo clic ravvicinato trasforma l'ultimo passo in «Doppio clic»:
        aggiungo un secondo riquadro, piu' grande e di un altro colore."""
        info, self.ultimo_box = self.ultimo_box, None
        if not info or not self.steps or self.steps[-1] is not info["step"]:
            return
        s = info["step"]
        s["testo"] = s["testo"].replace("Clic", "Doppio clic", 1)
        s["az"] = "doppio"
        if info["box"]:
            try:
                img = info.get("img")
                if img is None:  # riserva: riapro il file salvato
                    with Image.open(info["path"]) as im:
                        img = im.convert("RGB")
                cx, cy = info["box"]
                r = int(info["raggio"] * 1.55)
                ImageDraw.Draw(img).rectangle([cx - r, cy - r, cx + r, cy + r],
                                              outline=AZIONI["doppio"][1], width=info["spessore"])
                dati, _ = codifica_immagine(img, info["fmt"], info["q"], info.get("sub444", False))
                scrivi_bytes_atomico(Path(info["path"]), dati)
            except Exception as e:
                self.errori.append(repr(e))
                _log.exception("Errore nel disegnare il doppio clic")
        self._salva_json()

    # ---- eliminare un passo mentre si registra ----
    def eliminabile(self, st) -> bool:
        """Si possono togliere solo i passi di questa sessione: quelli di una ripresa precedente no."""
        img = st.get("img") or ""
        return bool(img) and st.get("tipo") != "ripresa" and Path(img).name not in self.immagini_prima

    def chiedi_elimina(self, img: str):
        """Dalla barretta: il lavoro lo fa il thread che salva i passi, così non si pestano i piedi."""
        self.q.put({"kind": "elimina", "img": img})

    def _elimina_passo(self, img: str):
        st = next((x for x in self.steps if x.get("img") == img and self.eliminabile(x)), None)
        if st is None:
            return  # già tolto (doppio clic sulla ×) o passo di una ripresa precedente
        if self.ultimo_box and self.ultimo_box["step"] is st:
            self.ultimo_box = None
        self.steps = [x for x in self.steps if x is not st]
        try:
            (self.dir / img).unlink()
        except OSError as e:
            self.errori.append(repr(e))
            _log.exception("Non riesco a togliere l'immagine del passo eliminato")
        k = 0
        for x in self.steps:  # i numeri restano consecutivi
            if x.get("tipo") != "ripresa":
                k += 1
                x["n"] = k
        self._salva_json()
        self.scrivi_html()

    # ---- salvataggi ----
    def _salva_json(self):
        try:
            scrivi_json_atomico(self.dir / "passi.json", {
                "progetto": self.dir.name,
                "titolo": self.titolo or self.dir.name,
                "creato": self.creato,
                "modalita": self.nome_modo,
                "versione": self.versione,
                **({"vm": True} if self.vm else {}),
                "passi": self.steps,
            })
        except OSError as e:
            self.errori.append(repr(e))
            _log.exception("Errore nel salvataggio di passi.json")

    def scrivi_html(self):
        try:
            genera_html(self.dir, self.titolo or self.dir.name, self.steps, self.nome_modo, self.creato,
                        versione=self.versione)
        except OSError as e:
            self.errori.append(repr(e))
            _log.exception("Errore nella creazione di index.html")


# --------------------------------------------------------------------------
# Pagina HTML (una per progetto: contiene i dati)
# --------------------------------------------------------------------------
HTML_TEMPLATE = r"""<!doctype html>
<html lang="it" data-tema="__TEMA__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITOLO__</title>
__FAVICON__
<style>
:root,:root[data-tema=scuro]{
  --fg:#f4f7fb;--mut:#a9b8cf;--card:rgba(255,255,255,.07);--cb:rgba(255,255,255,.13);
  --vetro:rgba(255,255,255,.11);--vetro-h:rgba(255,255,255,.2);--campo:#1c2636;--sel:rgba(193,58,242,.2);
  --a1:#3d6fff;--a2:#c13af2;--ok:#8be9b0;--err:#ffa08f;
  --bg:linear-gradient(160deg,#18212e 0%,#223044 55%,#2c3b52 100%);
  --glow1:rgba(14,70,254,.5);--glow2:rgba(127,66,247,.32);--sh:0 10px 30px rgba(0,0,0,.25)}
:root[data-tema=chiaro]{
  --fg:#1b2740;--mut:#5b6b88;--card:rgba(255,255,255,.72);--cb:rgba(255,255,255,.95);
  --vetro:rgba(49,65,84,.1);--vetro-h:rgba(49,65,84,.2);--campo:#ffffff;--sel:rgba(176,47,224,.14);
  --a1:#1f55ff;--a2:#b02fe0;--ok:#17724a;--err:#b42318;
  --bg:linear-gradient(160deg,#f5f7fb 0%,#e6ebf6 55%,#d4daf2 100%);
  --glow1:rgba(31,85,255,.16);--glow2:rgba(127,66,247,.22);--sh:0 10px 30px rgba(40,50,90,.12)}
__COLORI_CSS__
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;min-height:100vh;color:var(--fg);font:15px/1.55 "Segoe UI",system-ui,sans-serif;
  background:radial-gradient(60% 50% at 0% 100%,var(--glow1),transparent 70%),
             radial-gradient(55% 45% at 100% 0%,var(--glow2),transparent 70%),var(--bg);
  background-attachment:fixed}
.wrap{max-width:880px;margin:0 auto;padding:26px 18px 120px}
.top{display:flex;gap:14px;align-items:center;padding:16px 18px;border-radius:24px;
  background:var(--card);border:1px solid var(--cb);box-shadow:var(--sh);backdrop-filter:blur(10px)}
.logo{width:48px;height:48px;border-radius:14px;object-fit:contain;flex:none}
.tit{min-width:0;flex:1}
h1{margin:0;font-size:1.4rem;line-height:1.25;letter-spacing:-.01em;overflow-wrap:anywhere}
#sub{color:var(--mut);font-size:.8rem;margin-top:2px}
.tools{display:flex;gap:8px;flex:none}
.ib{width:40px;height:40px;border-radius:50%;border:1px solid var(--cb);background:var(--vetro);color:var(--fg);
  display:grid;place-items:center;cursor:pointer;text-decoration:none;padding:0;transition:background .12s}
.ib:hover{background:var(--vetro-h)}
.ib svg{width:20px;height:20px}
.ib.lbl{width:auto;padding:0 16px 0 12px;border-radius:999px;gap:7px;grid-auto-flow:column;font:inherit;font-weight:600;font-size:.85rem;white-space:nowrap}
.ib.lbl span{display:grid}
.hint{margin:12px 6px 0;color:var(--mut);font-size:.8rem}
#lista{display:grid;gap:16px;margin-top:18px}
.passo{--az:#3d6fff;display:grid;grid-template-columns:42px 1fr;gap:6px 12px;padding:18px;border-radius:24px;
  background:var(--card);border:1px solid var(--cb);box-shadow:var(--sh);break-inside:avoid}
.n{width:34px;height:34px;border-radius:50%;background:var(--az);color:#fff;display:grid;place-items:center;
  font:600 .85rem Consolas,"Cascadia Mono",monospace}
.ripresa{display:flex;align-items:center;gap:14px;padding:4px 6px;color:var(--mut);break-inside:avoid}
.ripresa::before,.ripresa::after{content:"";flex:1;height:1px;background:var(--cb)}
.ripresa p{margin:0;font-weight:600;font-size:.85rem;text-align:center;overflow-wrap:anywhere}
.d{margin:4px 0 0;font-weight:600;overflow-wrap:anywhere}
.m{margin:2px 0 12px;color:var(--mut);font-size:.78rem;overflow-wrap:anywhere}
[data-ed]{border-radius:8px;outline:none;cursor:text;padding:1px 6px;margin-left:-6px;margin-right:-6px;transition:background .12s}
[data-ed]:hover{background:var(--vetro)}
[data-ed]:focus{background:var(--vetro);box-shadow:0 0 0 2px var(--a1)}
[data-ed].cambiato{background:var(--sel)}
figure{margin:0;position:relative}
img.s{width:100%;height:auto;display:block;border-radius:14px;border:1px solid var(--cb);cursor:zoom-in}
.op{position:absolute;top:10px;right:10px;width:34px;height:34px;opacity:0;visibility:hidden;transition:opacity .12s,visibility .12s;
  background:var(--campo);box-shadow:0 4px 14px rgba(0,0,0,.3)}
.op svg{width:17px;height:17px}
.op.dl{right:52px}
.op:hover{background:var(--campo);box-shadow:0 4px 14px rgba(0,0,0,.3),0 0 0 2px var(--a1)}   /* resta pieno anche al passaggio del mouse */
.op.dl:hover{color:#e11d3f}
figure:hover .op,figure:focus-within .op{opacity:1;visibility:visible}
@media (hover:none){.op{opacity:1;visibility:visible}}
#sb{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);display:flex;gap:10px;align-items:center;
  padding:10px 12px 10px 20px;border-radius:999px;background:var(--campo);border:1px solid var(--cb);
  box-shadow:0 12px 36px rgba(0,0,0,.35);z-index:5;max-width:calc(100vw - 24px)}
#sb[hidden]{display:none}
#sbt{font-weight:600;font-size:.9rem}
.bt{border:0;border-radius:999px;padding:9px 18px;font:inherit;font-weight:600;font-size:.88rem;cursor:pointer;
  color:var(--fg);background:var(--vetro);white-space:nowrap}
.bt:hover{background:var(--vetro-h)}
.bt.p{color:#fff;background:linear-gradient(90deg,var(--a1),var(--a2))}
.bt.p:hover{filter:brightness(1.12);background:linear-gradient(90deg,var(--a1),var(--a2))}
.bt[hidden]{display:none}
#lb{position:fixed;inset:0;background:rgba(8,12,20,.94);display:flex;align-items:center;justify-content:center;overflow:auto;z-index:10}
#lb[hidden]{display:none}
#lb img{max-width:94vw;max-height:86vh;border-radius:12px;cursor:zoom-in}
#lb img.z{max-width:none;max-height:none;cursor:zoom-out;border-radius:0}
#lb button,#lb a{position:fixed;background:rgba(255,255,255,.12);color:#fff;border:0;border-radius:50%;width:44px;height:44px;
  font-size:22px;display:grid;place-items:center;cursor:pointer;text-decoration:none}
#lb button:hover,#lb a:hover{background:rgba(255,255,255,.24)}
#lbx{top:14px;right:14px}#lbo{top:14px;right:68px}
#lbp{left:14px;top:50%}#lbn{right:14px;top:50%}
#lbc{position:fixed;bottom:0;left:0;right:0;padding:14px 70px;color:#ddd;font-size:.85rem;text-align:center;background:linear-gradient(transparent,rgba(0,0,0,.7))}
@media (max-width:560px){.top{flex-wrap:wrap}.tools{margin-left:auto}.passo{grid-template-columns:1fr}}

/* ---- popup «Salvataggio in corso»: sfondo scuro, barra di avanzamento e dettagli ---- */
#sv{position:fixed;inset:0;z-index:30;display:flex;align-items:center;justify-content:center;padding:18px;
  background:rgba(6,9,18,.72);backdrop-filter:blur(5px)}
#sv[hidden]{display:none}
.sv-box{width:min(440px,100%);padding:26px 26px 20px;border-radius:24px;background:var(--campo);color:var(--fg);
  border:1px solid var(--cb);box-shadow:0 28px 70px rgba(0,0,0,.55);text-align:center}
.sv-rot{width:34px;height:34px;margin:0 auto 12px;border-radius:50%;border:3px solid var(--cb);border-top-color:#6d8bff;animation:svgira .9s linear infinite}
@keyframes svgira{to{transform:rotate(360deg)}}
.sv-box h2{margin:0 0 4px;font-size:1.15rem}
.sv-sub{margin:0 0 18px;color:var(--mut);font-size:.9rem}
.sv-bar{height:12px;border-radius:999px;background:var(--cb);overflow:hidden}
.sv-bar i{display:block;height:100%;width:0;border-radius:999px;background:linear-gradient(90deg,#3d6fff,#a855f7);transition:width .25s ease}
.sv-riga{display:flex;justify-content:space-between;gap:12px;margin:8px 2px 0;font-size:.88rem;color:var(--mut)}
.sv-riga b{color:var(--fg)}
.sv-det{margin-top:14px;padding:6px 14px;border-radius:999px;border:1px solid var(--cb);background:var(--vetro);color:var(--fg);font:inherit;font-size:.85rem;cursor:pointer}
.sv-det span{display:inline-block;transition:transform .2s}
.sv-det[aria-expanded="true"] span{transform:rotate(180deg)}
#svdet{margin-top:12px;padding:10px 14px;border-radius:14px;background:var(--vetro);text-align:left;font-size:.86rem}
#svdet[hidden]{display:none}
#svdet div{display:flex;justify-content:space-between;gap:14px;padding:3px 0}
#svdet b{font-weight:600;max-width:60%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media (prefers-reduced-motion:reduce){.sv-rot{animation:none}.sv-bar i{transition:none}}
/* ---- popup «Cerca» ---- */
#tv,#gu{position:fixed;inset:0;z-index:15;display:flex;align-items:center;justify-content:center;padding:18px;
  background:rgba(8,12,20,.6);backdrop-filter:blur(4px)}
#tv[hidden],#gu[hidden]{display:none}
.tv-box{width:min(680px,100%);max-height:min(720px,100%);display:flex;flex-direction:column;border-radius:24px;overflow:hidden;
  background:var(--campo);color:var(--fg);border:1px solid var(--cb);box-shadow:0 24px 60px rgba(0,0,0,.45)}
.tv-testa{display:flex;align-items:center;gap:12px;padding:16px 18px 10px}
.tv-testa h2{margin:0;font-size:1.1rem;flex:1}
.tv-testa small{color:var(--mut);font-weight:400;font-size:.8rem;margin-left:6px}
.tv-riga{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 18px 10px}
.tv-cerca{flex:1;min-width:0;margin:0;padding:10px 16px;border-radius:999px;border:1px solid var(--cb);background:var(--vetro);
  color:var(--fg);font:inherit;font-size:.9rem;outline:none}
.tv-cerca:focus{box-shadow:0 0 0 2px var(--a1)}
.tv-cerca::placeholder{color:var(--mut)}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--cb);background:var(--vetro);color:var(--fg);border-radius:999px;
  padding:5px 12px;font:inherit;font-size:.78rem;font-weight:600;cursor:pointer;--az:#3d6fff;transition:background .12s}
.chip:hover{background:var(--vetro-h)}
.chip[aria-pressed="true"]{color:#fff;border-color:transparent;background:linear-gradient(90deg,var(--a1),var(--a2))}
.chip i{width:9px;height:9px;border-radius:50%;background:var(--az);box-shadow:0 0 0 1.5px rgba(255,255,255,.55)}
.chip.fl[aria-expanded="true"]{background:var(--vetro-h)}
.chip.aa{padding:9px 13px}
.tv-aiuto{margin:-2px 20px 8px;color:var(--mut);font-size:.72rem}
.tv-filtri{display:grid;gap:9px;margin:0 18px 10px;padding:12px 14px;border-radius:16px;border:1px solid var(--cb);background:var(--vetro);
  max-height:38vh;overflow:auto}
.tv-filtri[hidden]{display:none}
.tv-g{display:grid;grid-template-columns:minmax(0,1fr);gap:6px;align-content:start}
.tv-gt{display:flex;align-items:center;justify-content:space-between;gap:8px;color:var(--mut);font-size:.72rem;font-weight:700;
  text-transform:uppercase;letter-spacing:.05em}
.tv-tn{display:flex;gap:2px}
.tv-tn button{border:0;background:none;color:var(--a1);font:inherit;font-size:.72rem;font-weight:600;text-transform:none;letter-spacing:0;
  padding:2px 6px;border-radius:8px;cursor:pointer}
.tv-tn button:hover{background:var(--vetro-h)}
.tv-ch{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.tv-lista{display:grid;gap:1px}
.tv-lista.tv-scorri{max-height:178px;overflow:auto;scrollbar-width:thin;scrollbar-color:var(--a1) transparent}
.ck{position:relative;display:flex;align-items:center;gap:9px;padding:5px 6px;border-radius:10px;cursor:pointer;font-size:.84rem;
  user-select:none;transition:background .12s}
.ck:hover{background:var(--vetro-h)}
.ck input{position:absolute;opacity:0;width:0;height:0}
.ck .bx{flex:none;width:18px;height:18px;border-radius:6px;border:1.5px solid var(--mut);background:transparent;display:grid;place-items:center;
  transition:background .12s,border-color .12s}
.ck .bx::after{content:"";width:9px;height:5px;border:2px solid #fff;border-top:0;border-right:0;transform:rotate(-45deg) translate(1px,-1px) scale(0);
  transition:transform .12s}
.ck input:checked+.bx{background:linear-gradient(135deg,var(--a1),var(--a2));border-color:transparent}
.ck input:checked+.bx::after{transform:rotate(-45deg) translate(1px,-1px) scale(1)}
.ck input:focus-visible+.bx{box-shadow:0 0 0 2px var(--a1)}
.ck .pt{flex:none;width:9px;height:9px;border-radius:50%;background:var(--az);margin-left:-2px}
.ck .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ck .cn{flex:none;font-style:normal;color:var(--mut);font-size:.74rem;font-variant-numeric:tabular-nums}
.tv-filtri input[type=time],.tv-fq{border:1px solid var(--cb);border-radius:10px;background:var(--campo);color:var(--fg);
  font:inherit;font-size:.8rem;padding:5px 8px;max-width:100%;color-scheme:inherit}
.tv-fq{width:100%;box-sizing:border-box}
.tv-ora{flex-wrap:nowrap}
.tv-ora input{flex:1;min-width:0}
.tv-fq[hidden]{display:none}
.tv-box mark{background:var(--a1);color:#fff;border-radius:4px;padding:0 2px}
#tvl{flex:1;min-height:0;overflow:auto;padding:0 10px 14px 14px;margin-right:4px;
  scrollbar-width:thin;scrollbar-color:var(--a1) transparent}
#tvl::-webkit-scrollbar{width:10px}
#tvl::-webkit-scrollbar-track{background:transparent;margin:6px 0}
#tvl::-webkit-scrollbar-thumb{border-radius:999px;border:2px solid transparent;background:linear-gradient(var(--a1),var(--a2)) padding-box}
#tvl::-webkit-scrollbar-thumb:hover{border-width:1px}
.tv-r{display:grid;grid-template-columns:34px 1fr auto;gap:2px 12px;align-items:center;width:100%;margin:0 0 6px;padding:10px 12px;
  --az:#3d6fff;border-radius:16px;border:1px solid var(--cb);background:var(--vetro);color:inherit;font:inherit;text-align:left;cursor:pointer;
  transition:background .12s,box-shadow .12s}
.tv-r:hover,.tv-r:focus-visible{background:var(--vetro-h);outline:none;box-shadow:0 0 0 2px var(--a1)}
.tv-r .n{width:30px;height:30px;font-size:.75rem;grid-row:span 2}
.tv-t{font-weight:600;font-size:.9rem;overflow-wrap:anywhere}
.tv-t.dig{font:600 .88rem Consolas,"Cascadia Mono",monospace;white-space:pre-wrap}
.tv-t i{font:inherit;font-weight:400;color:var(--mut);font-style:normal}
.tv-m{grid-column:2;color:var(--mut);font-size:.75rem;overflow-wrap:anywhere}
.tv-c{grid-column:3;grid-row:1 / span 2;width:32px;height:32px}
.tv-c svg{width:16px;height:16px}
.tv-sep{margin:12px 4px 8px;color:var(--mut);font-size:.72rem;font-weight:600;text-align:center}
.tv-vuoto{margin:26px 10px;color:var(--mut);text-align:center;font-size:.9rem}
.tv-grande{width:min(1080px,100%);height:min(90vh,860px);max-height:100%}
.tv-corpo{flex:1;min-height:0;display:grid;grid-template-columns:280px minmax(0,1fr)}
.tv-corpo #tvl{grid-column:2;grid-row:1}
.tv-corpo .tv-filtri{grid-column:1;grid-row:1}
@media (min-width:761px){
  .tv-corpo .tv-filtri{margin:0 4px 14px 18px;max-height:none;align-content:start;overflow:auto}
  .tv-corpo .tv-filtri{gap:16px}
  .chip.fl{display:none}
  .tv-grande .tv-r{padding:12px 14px;margin-bottom:8px}
  .tv-grande .tv-t{font-size:.95rem}
  .tv-grande .tv-m{font-size:.78rem}
}
@media (max-width:760px){
  .tv-grande{height:min(94vh,100%)}
  .tv-corpo{display:flex;flex-direction:column}
  .tv-corpo .tv-filtri{max-height:34vh;flex:none;display:none}
  .tv-corpo .tv-filtri.aperto{display:grid}
  .tv-corpo #tvl{flex:1}
}
.gu-box{width:min(760px,100%)}
.gu-testo{margin:0;padding:0 22px 6px;color:var(--mut);font-size:.9rem}
.gu-fig{display:grid;grid-template-columns:1fr 1fr;gap:14px;padding:12px 22px 4px;overflow:auto;min-height:0}
.gu-fig figure{margin:0;display:flex;flex-direction:column;gap:8px}
.gu-fig svg{width:100%;height:auto;display:block}
.gu-fig figcaption{font-size:.82rem;line-height:1.4}
.gu-fig figcaption b{color:var(--fg)}
.gu-piede{display:flex;justify-content:flex-end;padding:14px 22px 18px}
@media (max-width:620px){.gu-fig{grid-template-columns:1fr}}
.gu-fig figure{background:var(--vetro);border-radius:18px;padding:6px 6px 12px;color:var(--fg)}
.gu-fig figcaption{padding:0 10px}
.gu-n{color:var(--a2)!important;overflow-wrap:anywhere}
.sv-f{fill:var(--vetro-h)}.sv-w{fill:var(--campo);stroke:var(--mut);stroke-opacity:.35}.sv-d{fill:var(--mut);opacity:.5}
.sv-l{stroke:var(--mut);fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.sv-a{fill:var(--a1)}.sv-as{stroke:var(--a1);fill:none;stroke-width:2.5}.sv-sel{fill:var(--sel);stroke:var(--a2);stroke-width:1.6}
.sv-dash{stroke:var(--mut);stroke-width:1.3;stroke-dasharray:4 3;opacity:.7}
.sv-t{fill:var(--fg);font:600 12px "Segoe UI",system-ui,sans-serif}.sv-m{fill:var(--mut);font:11px "Segoe UI",system-ui,sans-serif}.sv-b{fill:#fff;font:600 12px "Segoe UI",system-ui,sans-serif}
.passo.trovato{animation:trovato 1.8s ease-out}
@keyframes trovato{0%,35%{box-shadow:0 0 0 3px var(--a1),0 0 34px var(--a2)}100%{box-shadow:var(--sh)}}
@media (prefers-reduced-motion:reduce){.passo.trovato{animation:none;box-shadow:0 0 0 3px var(--a1)}}
@media print{
  :root[data-tema]{--fg:#000;--mut:#555;--card:#fff;--cb:#ccc;--sh:none}
  body{background:#fff}
  .tools,.op,#lb,#sb,#tv,#gu,.hint{display:none!important}
  .top,.passo{backdrop-filter:none;box-shadow:none}
  [data-ed]:hover,[data-ed].cambiato{background:none}
}

/* ---- pannello «Stampa e salva» ---- */
#stampa{position:fixed;inset:0;z-index:20;display:none;flex-direction:column;background:var(--campo);color:var(--fg)}
body.sp #stampa{display:flex}
@media screen{body.sp{overflow:hidden}}
.sp-testa{display:flex;align-items:center;gap:12px;padding:12px 18px;border-bottom:1px solid var(--cb)}
.sp-testa h2{margin:0;font-size:1.05rem;flex:1}
.sp-corpo{flex:1;min-height:0;display:flex}
.sp-lato{width:340px;flex:none;overflow:auto;padding:14px 18px 24px;border-right:1px solid var(--cb)}
.sp-lato h3{margin:20px 0 8px;font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;color:var(--mut)}
.sp-lato h3:first-child{margin-top:2px}
.riga{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:9px 0;font-size:.85rem}
.seg{display:inline-flex;flex-wrap:wrap;background:var(--vetro);border-radius:999px;padding:2px}
.seg button{border:0;background:none;color:var(--fg);font:inherit;font-size:.78rem;padding:5px 10px;border-radius:999px;cursor:pointer}
.seg button.on{background:linear-gradient(90deg,var(--a1),var(--a2));color:#fff}
.chk{display:flex;align-items:center;gap:8px;margin:8px 0;font-size:.85rem;cursor:pointer}
.chk input{accent-color:var(--a1);width:16px;height:16px;margin:0}
.lp{display:grid;gap:2px;max-height:280px;overflow:auto;margin-top:8px;border:1px solid var(--cb);border-radius:12px;padding:4px}
.lp label{display:grid;grid-template-columns:auto 52px 1fr;gap:8px;align-items:center;padding:4px 6px;border-radius:8px;cursor:pointer;font-size:.78rem}
.lp label:hover{background:var(--vetro)}
.lp img{width:52px;height:32px;object-fit:cover;border-radius:4px;background:var(--vetro)}
.lp span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sp-prev{flex:1;min-width:0;display:flex;flex-direction:column}
.sp-zoom{display:flex;align-items:center;gap:8px;padding:8px 18px;font-size:.8rem;color:var(--mut);border-bottom:1px solid var(--cb)}
.sp-zoom .bt{padding:4px 12px}
#zv{min-width:44px;text-align:center}
#pnv{flex:1;min-height:0;overflow:auto;padding:18px;background:rgba(128,128,128,.2)}
#fogli{width:max-content;margin:0 auto}
.sp-piede{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 18px;border-top:1px solid var(--cb)}
.sp-piede .info{flex:1;min-width:200px;color:var(--mut);font-size:.8rem}
.bt:disabled{opacity:.45;cursor:default}
.foglio,.mis{font:13px/1.45 "Segoe UI",system-ui,sans-serif}
.foglio{position:relative;overflow:hidden;background:#fff;color:#111;margin:0 auto 16px;box-shadow:0 4px 22px rgba(0,0,0,.4);
  -webkit-print-color-adjust:exact;print-color-adjust:exact;break-after:page;page-break-after:always}
.foglio:last-child{break-after:auto;page-break-after:auto}
html[data-tema=scuro] .foglio.tema{background:#18212e;color:#f4f7fb}
html[data-tema=chiaro] .foglio.tema{background:#f5f7fb;color:#1b2740}
.mis{position:fixed;left:-99999px;top:0;visibility:hidden;pointer-events:none}
.fc,.mis{display:flex;flex-direction:column;gap:14px}
.fc>*,.mis>*{flex:none}
.ph{display:flow-root}
.ph h1{margin:0 0 2px;font-size:20px;line-height:1.25;overflow-wrap:anywhere}
.ph .sub{color:#666;font-size:11px;margin-bottom:6px}
.tema .ph .sub,.tema .pm,.tema .prip{color:#9aa9c2}
.pb{display:flex;flex-direction:column;gap:6px}
.pbh{display:flex;gap:10px;align-items:flex-start}
.pn{flex:none;width:26px;height:26px;border-radius:50%;background:var(--az,#3d6fff);color:#fff;display:grid;place-items:center;font:600 11px Consolas,"Cascadia Mono",monospace}
.pd{margin:2px 0 0;font-weight:600;overflow-wrap:anywhere}
.pm{margin:0;color:#666;font-size:11px;overflow-wrap:anywhere}
.pim img{display:block;max-width:100%;border:1px solid #c9c9c9;border-radius:6px}
.pb.fx .pim{flex:1;min-height:0;overflow:hidden}
.pb.fx .pim img{max-height:100%}
.prip{color:#666;font-size:11px;font-weight:600;border-top:1px solid #c9c9c9;padding-top:6px}
.pf{position:absolute;display:flex;justify-content:space-between;gap:12px;font-size:10px;color:#777}
.pft{max-width:70%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media (max-width:760px){
  .sp-corpo{flex-direction:column}
  .sp-lato{width:auto;max-height:46%;border-right:0;border-bottom:1px solid var(--cb)}
}
@media print{
  body.sp{background:#fff!important;min-height:0}
  body.sp .wrap,body.sp #sb,body.sp #lb,body.sp .mis{display:none!important}
  body.sp #stampa{position:static;display:block;background:none}
  body.sp .sp-testa,body.sp .sp-lato,body.sp .sp-zoom,body.sp .sp-piede{display:none!important}
  body.sp .sp-corpo,body.sp .sp-prev{display:block}
  body.sp #pnv{overflow:visible;padding:0;background:none}
  body.sp #fogli{zoom:1!important;width:auto;margin:0}
  body.sp .foglio{margin:0;box-shadow:none}
}
</style>
</head>
<body>
<div class="wrap">
<header class="top">
__LOGO__
<div class="tit"><h1 id="titolo"></h1><div id="sub"></div></div>
<div class="tools">
<button class="ib lbl" id="btv" type="button" title="Cerca nei passi (Ctrl+K)"><span id="btvi"></span>Cerca</button>
<button class="ib" id="btema" type="button"></button>
<button class="ib" id="bpdf" type="button" title="Stampa e salva (Ctrl+P)"></button>
</div>
</header>
<p class="hint">Clicca sul titolo o su una descrizione per modificarla, o sul cestino di un'immagine per togliere il passo: la copia si salva in una nuova cartella «_modificato».</p>
<div id="lista"></div>
</div>

<div id="sb" hidden>
<span id="sbt"></span>
<button class="bt" id="bann" type="button">Annulla</button>
<button class="bt p" id="bsal" type="button">Salva copia</button>
</div>

<div id="sv" hidden role="alertdialog" aria-modal="true" aria-labelledby="svt">
<div class="sv-box">
<div class="sv-rot" aria-hidden="true"></div>
<h2 id="svt">Salvataggio in corso</h2>
<p class="sv-sub">Attendi un momento e non chiudere questa pagina.</p>
<div class="sv-bar" id="svb" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><i id="svbi"></i></div>
<div class="sv-riga"><span id="svfase">Preparo la cartella…</span><b id="svp">0%</b></div>
<button class="sv-det" id="svd" type="button" aria-expanded="false" aria-controls="svdet">Mostra i dettagli <span>⌄</span></button>
<div id="svdet" hidden>
<div>Immagini copiate<b id="svc">0 / 0</b></div>
<div>Elementi che mancano<b id="svm">0</b></div>
<div>File in corso<b id="svf">—</b></div>
</div>
</div>
</div>

<div id="tv" hidden>
<div class="tv-box tv-grande" role="dialog" aria-modal="true" aria-labelledby="tvt">
<div class="tv-testa"><h2 id="tvt">Cerca<small id="tvn"></small></h2><button class="ib" id="tvx" type="button" title="Chiudi (Esc)">✕</button></div>
<div class="tv-riga"><input class="tv-cerca" id="tvq" type="search" placeholder="Cerca parole nei passi…" autocomplete="off" spellcheck="false"><button class="chip aa" id="tvcs" type="button" aria-pressed="false" title="Distingui maiuscole e minuscole">Aa</button></div>
<div class="tv-riga" id="tvm">
<button class="chip" type="button" data-m="all" aria-pressed="true">Tutte le parole</button>
<button class="chip" type="button" data-m="any" aria-pressed="false">Una qualsiasi</button>
<button class="chip" type="button" data-m="frase" aria-pressed="false">Frase esatta</button>
<button class="chip fl" id="tvfb" type="button" aria-expanded="false">Filtri</button>
</div>
<p class="tv-aiuto">-parola esclude una parola · "tra virgolette" cerca una frase</p>
<div class="tv-corpo">
<div class="tv-filtri" id="tvf">
<div class="tv-g"><div class="tv-gt"><span>Cerca in</span></div><div class="tv-lista" id="tvd">
<label class="ck"><input type="checkbox" data-d="desc" checked><span class="bx"></span><span class="nm">Descrizioni</span></label>
<label class="ck"><input type="checkbox" data-d="dig" checked><span class="bx"></span><span class="nm">Testi digitati</span></label>
<label class="ck"><input type="checkbox" data-d="fin" checked><span class="bx"></span><span class="nm">Titoli delle finestre</span></label></div></div>
<div class="tv-g"><div class="tv-gt"><span>Azione</span><span class="tv-tn"><button type="button" data-g="az" data-t="1">Tutte</button><button type="button" data-g="az" data-t="0">Nessuna</button></span></div><div class="tv-lista" id="tvaz"></div></div>
<div class="tv-g"><div class="tv-gt"><span>Finestra</span><span class="tv-tn"><button type="button" data-g="fin" data-t="1">Tutte</button><button type="button" data-g="fin" data-t="0">Nessuna</button></span></div><input class="tv-fq" id="tvfq" type="search" placeholder="Trova una finestra…" autocomplete="off" hidden><div class="tv-lista tv-scorri" id="tvfin"></div></div>
<div class="tv-g"><div class="tv-gt"><span>Mostra solo</span></div><div class="tv-lista">
<label class="ck"><input type="checkbox" id="tvdig"><span class="bx"></span><span class="nm">Testi digitati</span><em class="cn" id="tvdign"></em></label>
<label class="ck" title="Passi con la descrizione cambiata"><input type="checkbox" id="tvmod"><span class="bx"></span><span class="nm">Descrizioni modificate</span><em class="cn" id="tvmodn"></em></label></div></div>
<div class="tv-g"><div class="tv-gt"><span>Ora</span></div><div class="tv-ch tv-ora"><input type="time" id="tvda" title="Dalle"><span>–</span><input type="time" id="tvaa" title="Alle"></div></div>
<div class="tv-g"><button class="chip" type="button" id="tvres">Azzera filtri</button></div>
</div>
<div id="tvl"></div>
</div>
</div>
</div>

<div id="gu" hidden>
<div class="tv-box gu-box" role="dialog" aria-modal="true" aria-labelledby="gut">
<div class="tv-testa"><h2 id="gut">Prima di salvare: collega la cartella</h2><button class="ib" id="gux" type="button" title="Chiudi (Esc)">✕</button></div>
<p class="gu-testo">Per creare la copia, il browser deve poter scrivere nella cartella che contiene i tuoi progetti. Windows ti farà scegliere la cartella: di solito basta farlo una volta.</p>
<div class="gu-fig" id="gufig"></div>
<div class="gu-piede"><button class="bt p" id="guok" type="button">Ho capito</button></div>
</div>
</div>

<div id="lb" hidden>
<button id="lbx" title="Chiudi (Esc)">✕</button>
<a id="lbo" target="_blank" title="Apri l'immagine da sola"></a>
<button id="lbp" title="Precedente (←)">‹</button>
<button id="lbn" title="Successivo (→)">›</button>
<img id="lbi" alt="">
<div id="lbc"></div>
</div>

<div id="stampa" role="dialog" aria-label="Stampa e salva">
<style id="pgstyle"></style>
<div class="sp-testa"><h2>Stampa e salva</h2><button class="bt" id="spx" type="button">Chiudi</button></div>
<div class="sp-corpo">
<div class="sp-lato">
<h3>Passi da includere</h3>
<div class="riga"><span id="spn"></span><span><button class="bt" id="spt" type="button">Tutti</button> <button class="bt" id="spz" type="button">Nessuno</button></span></div>
<div class="lp" id="lp"></div>
<h3>Pagina</h3>
<div class="riga">Formato<div class="seg" data-k="carta"><button type="button" data-v="a4">A4</button><button type="button" data-v="letter">Letter</button></div></div>
<div class="riga">Orientamento<div class="seg" data-k="orient"><button type="button" data-v="v">Verticale</button><button type="button" data-v="o">Orizzontale</button></div></div>
<div class="riga">Margini<div class="seg" data-k="margini"><button type="button" data-v="s">Stretti</button><button type="button" data-v="n">Normali</button><button type="button" data-v="l">Larghi</button></div></div>
<h3>Disposizione</h3>
<div class="riga">Passi per pagina<div class="seg" data-k="per"><button type="button" data-v="auto">Auto</button><button type="button" data-v="1">1</button><button type="button" data-v="2">2</button><button type="button" data-v="3">3</button><button type="button" data-v="4">4</button></div></div>
<div class="riga" id="rimm">Immagini<div class="seg" data-k="imm"><button type="button" data-v="g">Grande</button><button type="button" data-v="m">Media</button><button type="button" data-v="p">Piccola</button></div></div>
<h3>Contenuto</h3>
<label class="chk"><input type="checkbox" data-k="titolo">Titolo e data in alto</label>
<label class="chk"><input type="checkbox" data-k="descr">Descrizioni dei passi</label>
<label class="chk"><input type="checkbox" data-k="meta">Ora e finestra</label>
<label class="chk"><input type="checkbox" data-k="shot">Screenshot</label>
<label class="chk"><input type="checkbox" data-k="num">Numero di pagina</label>
<label class="chk"><input type="checkbox" data-k="bianco">Sfondo bianco (risparmia inchiostro)</label>
</div>
<div class="sp-prev">
<div class="sp-zoom">Anteprima
<button class="bt" id="zm" type="button" title="Riduci">−</button><span id="zv"></span><button class="bt" id="zp" type="button" title="Ingrandisci">+</button><button class="bt" id="za" type="button">Adatta</button></div>
<div id="pnv"><div id="fogli"></div></div>
</div>
</div>
<div class="sp-piede">
<span class="info"><span id="spi"></span><br>Per il PDF scegli «Salva come PDF» come stampante nella finestra che si apre.</span>
<button class="bt" id="spm" type="button" title="Elenco dei passi in testo Markdown (i link alle immagini sono relativi alla cartella del progetto)">Salva elenco (.md)</button>
<button class="bt p" id="sps" type="button">Stampa / Salva PDF…</button>
</div>
</div>
<div class="mis" id="misura"></div>

__DATI__
<script>
const D=JSON.parse(document.getElementById('dati').textContent);
const $=s=>document.querySelector(s);
const pad=n=>String(n).padStart(2,'0');
let cur=-1;
const base={titolo:D.titolo,testi:D.passi.map(p=>p.testo)};
/* passi tolti dalla pagina: l'originale non cambia finché non salvi la copia; «Annulla» li rimette */
const eliminati=[];
const inizio={passi:[],testi:[],n:[]};
function snapshot(){inizio.passi=D.passi.slice();inizio.testi=base.testi.slice();inizio.n=D.passi.map(p=>p.n);eliminati.length=0;}
snapshot();
function rinumera(){let k=0;D.passi.forEach(p=>{if(p.tipo!=='ripresa')p.n=++k;});}
function elimina(i){
  const p=D.passi[i];
  if(!p||p.tipo==='ripresa')return;
  eliminati.push(p);
  D.passi.splice(i,1);base.testi.splice(i,1);
  rinumera();
  SEL.clear();selInit=false;   /* la selezione per la stampa si rifà da capo */
  render();aggiorna();
}

/* ---- icone ---- */
const ICONE={
  sole:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  luna:'<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  pdf:'<path d="M6 9V3h12v6"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8" rx="1"/>',
  apri:'<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  cestino:'<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/>',
  unico:'<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M12 12v6M9 15l3 3 3-3"/>',
  cerca:'<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M8.5 11h5M11 8.5v5"/>',
  copia:'<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>'
};
const svg=n=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+ICONE[n]+'</svg>';

/* ---- tema ---- */
function iconaTema(){
  const scuro=document.documentElement.dataset.tema==='scuro';
  $('#btema').innerHTML=svg(scuro?'sole':'luna');
  $('#btema').title=scuro?'Tema chiaro':'Tema scuro';
}
try{const t=localStorage.getItem('tema');if(t==='scuro'||t==='chiaro')document.documentElement.dataset.tema=t;}catch(e){}
$('#btema').onclick=()=>{
  const t=document.documentElement.dataset.tema==='scuro'?'chiaro':'scuro';
  document.documentElement.dataset.tema=t;
  try{localStorage.setItem('tema',t);}catch(e){}
  iconaTema();
};
$('#bpdf').innerHTML=svg('pdf');
$('#bpdf').onclick=()=>apriStampa();
iconaTema();

/* ---- modifica cliccando sul testo ---- */
const az=p=>p.az||(p.tipo==='drag'?'drag':p.tipo==='tasto'?'tasto':'sinistro');
const reali=()=>D.passi.filter(p=>p.tipo!=='ripresa').length;
function edita(el,riferimento,leggi,scrivi){
  el.setAttribute('data-ed','');
  el.contentEditable='plaintext-only';
  if(el.contentEditable!=='plaintext-only')el.contentEditable='true';
  el.spellcheck=false;el.title='Clicca per modificare';
  let prima='';
  const stato=()=>el.classList.toggle('cambiato',leggi()!==riferimento());
  el.addEventListener('focus',()=>{prima=leggi();});
  el.addEventListener('input',()=>{scrivi(el.textContent);stato();aggiorna();});
  el.addEventListener('keydown',e=>{
    if(e.key==='Enter'){e.preventDefault();el.blur();}
    else if(e.key==='Escape'){e.preventDefault();scrivi(prima);el.textContent=prima;stato();aggiorna();el.blur();}
  });
  el.addEventListener('blur',()=>{
    let t=el.textContent.replace(/\s+/g,' ').trim();
    if(!t)t=riferimento();
    scrivi(t);el.textContent=t;stato();aggiorna();
  });
  stato();
}
function render(){
  const h=$('#titolo');h.textContent=D.titolo;
  edita(h,()=>base.titolo,()=>D.titolo,t=>{D.titolo=t;document.title=t;});
  document.title=D.titolo;
  let dt=D.creato;
  try{dt=new Date(D.creato).toLocaleString('it-IT',{dateStyle:'short',timeStyle:'short'});}catch(e){}
  $('#sub').textContent=reali()+' passi · '+dt+' · '+D.modalita+(D.versione?' · versione '+D.versione:'');
  const L=$('#lista');L.textContent='';
  D.passi.forEach((p,i)=>{
    if(p.tipo==='ripresa'){
      const r=document.createElement('div');r.className='ripresa';
      const rt=document.createElement('p');rt.textContent=p.testo;
      edita(rt,()=>base.testi[i],()=>p.testo,x=>{p.testo=x;});
      r.append(rt);L.append(r);return;
    }
    const a=document.createElement('article');a.className='passo';a.dataset.az=az(p);a.dataset.i=i;
    const n=document.createElement('div');n.className='n';n.textContent=pad(p.n);
    const c=document.createElement('div');c.style.minWidth='0';
    const d=document.createElement('p');d.className='d';d.textContent=p.testo;
    edita(d,()=>base.testi[i],()=>p.testo,t=>{p.testo=t;});
    const m=document.createElement('p');m.className='m';m.textContent=p.ora+(p.finestra?' · '+p.finestra:'');
    const f=document.createElement('figure');
    const im=document.createElement('img');im.className='s';im.loading='lazy';im.src=p.img;im.alt='Passo '+p.n;
    im.addEventListener('click',()=>apriLb(i));
    const o=document.createElement('a');o.className='ib op';o.href=p.img;o.target='_blank';o.title="Apri l'immagine da sola";o.innerHTML=svg('apri');
    o.addEventListener('click',e=>{if(p.img.startsWith('data:')){e.preventDefault();apriBlob(p.img);}});
    const x=document.createElement('button');x.type='button';x.className='ib op dl';x.title='Elimina questo passo';x.innerHTML=svg('cestino');
    x.addEventListener('click',()=>elimina(i));
    f.append(im,o,x);c.append(d,m,f);a.append(n,c);L.append(a);
  });
  if(!D.passi.length)L.textContent='Nessun passo registrato.';
}

/* ---- collegamento alla cartella dei progetti: ricordata dal browser (IndexedDB), spiegata con un popup ---- */
function dbApri(){return new Promise((ok,ko)=>{try{const r=indexedDB.open('registratore-azioni',1);r.onupgradeneeded=()=>r.result.createObjectStore('cartelle');r.onsuccess=()=>ok(r.result);r.onerror=()=>ko(r.error);}catch(e){ko(e);}});}
async function dbLeggi(){
  try{const db=await dbApri();return await new Promise(ok=>{const q=db.transaction('cartelle').objectStore('cartelle').get('radice');q.onsuccess=()=>ok(q.result||null);q.onerror=()=>ok(null);});}
  catch(e){return null;}
}
async function dbScrivi(h){
  try{const db=await dbApri();await new Promise(ok=>{const t=db.transaction('cartelle','readwrite');t.objectStore('cartelle').put(h,'radice');t.oncomplete=ok;t.onerror=ok;});}
  catch(e){}
}
/* i progetti possono stare in una sezione: Radice/Sezione/Progetto. La sezione si ricava dal percorso della pagina. */
function sezioneDaPercorso(){
  try{
    if(location.protocol==='file:'){
      const p=decodeURIComponent(location.pathname).split('/').filter(Boolean);
      if(p.length>=3)return p[p.length-3];
    }
  }catch(e){}
  return '';
}
async function trovaProgetto(radice,orig){
  const prova=async dir=>{try{return await dir.getDirectoryHandle(orig);}catch(e){return null;}};
  const cand=sezioneDaPercorso();
  if(cand&&cand!==radice.name){   /* la cartella scelta contiene le sezioni: entro in quella giusta */
    try{const sez=await radice.getDirectoryHandle(cand);const src=await prova(sez);if(src)return {genitore:sez,src};}catch(e){}
  }
  let src=await prova(radice);    /* la cartella scelta contiene direttamente il progetto (anche se è la sezione) */
  if(src)return {genitore:radice,src};
  try{                            /* ultima possibilità: cerco in tutte le sezioni */
    for await(const [n,h] of radice.entries()){
      if(h.kind!=='directory'||n==='backup cancellati')continue;
      src=await prova(h);if(src)return {genitore:h,src};
    }
  }catch(e){}
  return null;
}
async function radiceCollegata(orig){
  const h=await dbLeggi();if(!h)return null;
  try{
    const o={mode:'readwrite'};
    if(await h.queryPermission(o)!=='granted'&&await h.requestPermission(o)!=='granted')return null;
    if(!await trovaProgetto(h,orig))return null;   /* contiene davvero questo progetto (anche dentro una sezione)? */
    return h;
  }catch(e){return null;}
}
const escH=t=>String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const FOLDER='<path d="M0 3a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H2a2 2 0 0 1-2-2z"/>';
function figure(){
  const nome=String(nomeCartella()),nomeEsc=escH(nome);
  const corto=escH(nome.length>15?nome.slice(0,14)+'…':nome);
  return [
  '<figure><svg viewBox="101 22 210 165" role="img" aria-label="Scegli la cartella che contiene il progetto '+nomeEsc+'">'+
  '<rect class="sv-w" x="118" y="34" width="176" height="140" rx="12"/>'+
  '<circle cx="130" cy="46" r="2.5" class="sv-d"/><circle cx="139" cy="46" r="2.5" class="sv-d"/><circle cx="148" cy="46" r="2.5" class="sv-d"/>'+
  '<rect class="sv-sel" x="127" y="58" width="158" height="38" rx="10"/>'+
  '<g class="sv-a" transform="translate(136 69)">'+FOLDER+'</g><text class="sv-t" x="164" y="82" style="font-size:11.5px">I miei progetti</text>'+
  '<circle class="sv-a" cx="268" cy="77" r="9"/><path d="M263.5 77l3.5 3.5 6-7" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'+
  '<rect x="140" y="104" width="145" height="40" rx="10" fill="none" class="sv-dash"/>'+
  '<g class="sv-l" transform="translate(150 114)">'+FOLDER+'</g><text class="sv-t" x="178" y="123" style="font-size:12px;fill:var(--a2)">'+corto+'<title>'+nomeEsc+'</title></text>'+
  '<text class="sv-m" x="178" y="136">non questa</text>'+
  '<g class="sv-l" transform="translate(150 152)"><path d="M3 0h8l5 5v11H3z"/></g><text class="sv-m" x="174" y="164">index.html</text>'+
  '</svg><figcaption><b>1.</b> Scegli la cartella che <b>contiene</b> il progetto <b class="gu-n">«'+nomeEsc+'»</b>, non il progetto stesso (va bene anche la cartella con tutte le sezioni).</figcaption></figure>',
  '<figure><svg viewBox="5 22 210 165" role="img" aria-label="Premi Seleziona cartella">'+
  '<rect class="sv-w" x="12" y="30" width="196" height="146" rx="12"/>'+
  '<text class="sv-t" x="26" y="53">Seleziona cartella</text><line class="sv-l" x1="22" y1="62" x2="198" y2="62" opacity=".5"/>'+
  '<rect class="sv-sel" x="22" y="70" width="176" height="30" rx="9"/><g class="sv-a" transform="translate(32 78)">'+FOLDER+'</g><text class="sv-t" x="60" y="90" style="font-size:11.5px">I miei progetti</text>'+
  '<g class="sv-l" transform="translate(32 110)">'+FOLDER+'</g><text class="sv-m" x="60" y="122">Altre cartelle…</text>'+
  '<rect class="sv-f" x="66" y="142" width="50" height="24" rx="12"/><text class="sv-m" x="76" y="158">Annulla</text>'+
  '<rect class="sv-a" x="122" y="142" width="74" height="24" rx="12"/><text class="sv-b" x="131" y="158" style="font-size:11.5px">Seleziona</text>'+
  '<rect class="sv-as" x="117" y="137" width="84" height="34" rx="17"/>'+
  '</svg><figcaption><b>2.</b> Premi <b>Seleziona cartella</b> e, se il browser lo chiede, <b>Consenti modifiche</b>.</figcaption></figure>'
  ].join('');
}
function spiegaCartella(){
  return new Promise(ok=>{
    $('#gufig').innerHTML=figure();
    const fine=v=>{$('#gu').hidden=true;document.removeEventListener('keydown',tasto,true);$('#guok').onclick=$('#gux').onclick=$('#gu').onclick=null;ok(v);};
    const tasto=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();fine(false);}};
    document.addEventListener('keydown',tasto,true);
    $('#guok').onclick=()=>fine(true);
    $('#gux').onclick=()=>fine(false);
    $('#gu').onclick=e=>{if(e.target.id==='gu')fine(false);};
    $('#gu').hidden=false;$('#guok').focus();
  });
}

/* ---- barra «Salva copia» ---- */
let nota='',occupato=false,timerNota=0;
function modifiche(){
  let n=D.passi.filter((p,i)=>p.testo!==base.testi[i]).length+eliminati.length;
  if(D.titolo!==base.titolo)n++;
  return n;
}
function aggiorna(){
  const n=modifiche();
  const sb=$('#sb');
  if(!n&&!nota){sb.hidden=true;return;}
  sb.hidden=false;
  $('#sbt').textContent=nota||(n===1?'1 modifica':n+' modifiche');
  const mostra=n>0&&!occupato;
  $('#bann').hidden=!mostra;$('#bsal').hidden=!mostra;
}
function avviso(t,ms){
  nota=t;aggiorna();clearTimeout(timerNota);
  if(ms)timerNota=setTimeout(()=>{nota='';aggiorna();},ms);
}
$('#bann').onclick=()=>{
  D.titolo=base.titolo;
  D.passi.length=0;inizio.passi.forEach((p,k)=>{p.n=inizio.n[k];D.passi.push(p);});
  base.testi=inizio.testi.slice();
  D.passi.forEach((p,i)=>{p.testo=base.testi[i];});
  eliminati.length=0;SEL.clear();selInit=false;
  render();aggiorna();
};
window.addEventListener('beforeunload',e=>{if(modifiche()>0){e.preventDefault();e.returnValue='';}});

function nomeCartella(){
  try{
    if(location.protocol==='file:'){
      const p=decodeURIComponent(location.pathname).split('/').filter(Boolean);
      if(p.length>=2)return p[p.length-2];
    }
  }catch(e){}
  return D.progetto||'progetto';
}
async function esiste(dir,nome){
  try{await dir.getDirectoryHandle(nome);return true;}
  catch(e){if(e.name==='NotFoundError')return false;if(e.name==='TypeMismatchError')return true;throw e;}
}
async function testoDi(dir,nome){return await (await (await dir.getFileHandle(nome)).getFile()).text();}
async function scrivi(dir,nome,contenuto){
  const w=await (await dir.getFileHandle(nome,{create:true})).createWritable();
  await w.write(contenuto);await w.close();
}
function svApri(){svDett(false);svAgg(0,1,'Preparo la cartella…','',0,0);$('#sv').hidden=false;}
function svChiudi(){$('#sv').hidden=true;}
function svDett(v){$('#svdet').hidden=!v;$('#svd').setAttribute('aria-expanded',v?'true':'false');}
$('#svd').onclick=()=>svDett($('#svdet').hidden);
/* fatti/tot = elementi da scrivere (immagini + passi.json + index.html); copiate/ntot = solo le immagini */
function svAgg(fatti,tot,fase,file,copiate,ntot){
  const p=tot?Math.min(100,Math.round(fatti*100/tot)):0;
  $('#svbi').style.width=p+'%';$('#svp').textContent=p+'%';$('#svb').setAttribute('aria-valuenow',p);
  $('#svfase').textContent=fase;
  $('#svc').textContent=copiate+' / '+ntot;
  $('#svm').textContent=Math.max(0,tot-fatti);
  $('#svf').textContent=file||'—';
}
async function salva(){
  if(occupato||!modifiche())return;
  if(gia_unico()){avviso('Questo è un file unico: per fare una copia modificata apri index.html dalla cartella del progetto.',9000);return;}
  if(!window.showDirectoryPicker){avviso('Per salvare la copia serve Microsoft Edge o Google Chrome.',9000);return;}
  let radice=await radiceCollegata(nomeCartella());   /* già collegata in passato e ancora valida: niente domande */
  if(!radice){
  if(!await spiegaCartella())return;                  /* prima ti spiego cosa sta per succedere */
  try{radice=await window.showDirectoryPicker({id:'registratore-azioni',mode:'readwrite',startIn:'documents'});}
  catch(e){
    if(e.name==='AbortError')return;
    avviso(e.name==='SecurityError'
      ?'Il browser non permette quella cartella: scegli la cartella dei progetti (non Documenti o Desktop).'
      :'Non riesco ad aprire la cartella: '+e.message,9000);
    return;
  }
  }
  occupato=true;aggiorna();svApri();
  let creata='',genitore=null;   /* se qualcosa va storto a metà, tolgo la copia incompleta: niente cartelle a metà in giro */
  try{
    const orig=nomeCartella();
    const trovato=await trovaProgetto(radice,orig);
    if(!trovato)throw new Error('scegli la cartella che CONTIENE «'+orig+'» (la cartella dei progetti o la sua sezione), non il progetto stesso');
    const src=trovato.src;genitore=trovato.genitore;
    dbScrivi(radice);   /* la ricordo: la prossima volta non serve sceglierla di nuovo */
    const radiceNome=orig.replace(/_modificato(_\d+)?$/,'')+'_modificato';
    let nome=radiceNome,k=2;
    while(await esiste(genitore,nome))nome=radiceNome+'_'+(k++);
    const dest=await genitore.getDirectoryHandle(nome,{create:true});
    creata=nome;

    const sorg=await src.getDirectoryHandle('immagini');
    const dimm=await dest.getDirectoryHandle('immagini',{create:true});
    const file=[];
    const tolte=new Set(eliminati.map(p=>p.img.split('/').pop()));   /* gli screenshot dei passi eliminati non vanno nella copia */
    for await(const [n,h] of sorg.entries())if(h.kind==='file'&&!tolte.has(n))file.push([n,h]);
    let fatti=0;const tot=file.length+2;
    svAgg(0,tot,'Copio le immagini…','',0,file.length);
    for(const [n,h] of file){
      svAgg(fatti,tot,'Copio le immagini…',n,fatti,file.length);
      const w=await (await dimm.getFileHandle(n,{create:true})).createWritable();
      await (await h.getFile()).stream().pipeTo(w);
      fatti++;
    }
    svAgg(fatti,tot,'Scrivo i passi…','passi.json',fatti,file.length);

    const passi=D.passi.map((p,i)=>{
      const q=Object.assign({},p);
      if(p.testo!==base.testi[i]&&!q.testo_originale)q.testo_originale=base.testi[i];
      return q;
    });
    const dati={progetto:nome,titolo:D.titolo,creato:D.creato,modalita:D.modalita,versione:D.versione||null,passi:passi};
    await scrivi(dest,'passi.json',JSON.stringify(dati,null,2));
    svAgg(fatti+1,tot,'Scrivo la pagina…','index.html',fatti,file.length);

    const html=paginaConDati(await testoDi(src,'index.html'),nome,passi);
    await scrivi(dest,'index.html',html);
    svAgg(tot,tot,'Fatto','',fatti,file.length);

    creata='';
    base.titolo=D.titolo;base.testi=D.passi.map(p=>p.testo);
    D.passi.forEach((p,i)=>{if(passi[i].testo_originale)p.testo_originale=passi[i].testo_originale;});
    snapshot();
    occupato=false;
    svChiudi();
    render();
    avviso('✓ Creata la cartella «'+nome+'». L\'originale non è cambiato.',10000);
  }catch(e){
    occupato=false;svChiudi();
    if(creata&&genitore){try{await genitore.removeEntry(creata,{recursive:true});}catch(_){}}
    avviso('Non sono riuscito a salvare: '+e.message,12000);
  }
}
$('#bsal').onclick=salva;

/* inserisce i dati (e il titolo) nella pagina index.html di un progetto */
function paginaConDati(html,nome,passi){
    const LT='<';  /* spezzo le etichette HTML: dentro uno script il browser le leggerebbe come vere */
    const blocco=LT+'!--DATI-->'+LT+'script id="dati" type="application/json">'+
      JSON.stringify({progetto:nome,titolo:D.titolo,creato:D.creato,modalita:D.modalita,versione:D.versione||null,passi:passi}).replace(/</g,'\\u003c')+
      LT+'/script>'+LT+'!--/DATI-->';
    const esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    return html.replace(new RegExp(LT+'!--DATI-->[\\s\\S]*?'+LT+'!--/DATI-->'),()=>blocco)
             .replace(/<title>[\s\S]*?<\/title>/,()=>'<title>'+esc(D.titolo)+'</title>');
}

/* ---- esporta come file unico: le immagini finiscono dentro la pagina ---- */
const MIME={jpg:'image/jpeg',jpeg:'image/jpeg',png:'image/png',webp:'image/webp'};
const gia_unico=()=>D.passi.some(p=>p.img&&p.img.startsWith('data:'));
function inBase64(file){
  return new Promise((ok,ko)=>{
    const r=new FileReader();
    r.onload=()=>ok(String(r.result).split(',')[1]);
    r.onerror=()=>ko(r.error);
    r.readAsDataURL(file);
  });
}
function apriBlob(u){fetch(u).then(r=>r.blob()).then(b=>window.open(URL.createObjectURL(b),'_blank')).catch(()=>{});}
async function fileEsiste(dir,nome){
  try{await dir.getFileHandle(nome);return true;}
  catch(e){if(e.name==='NotFoundError')return false;if(e.name==='TypeMismatchError')return true;throw e;}
}



/* ---- lettore immagini ---- */
function apriLb(i){
  cur=i;const p=D.passi[i];
  $('#lbi').className='';$('#lbi').src=p.img;$('#lbo').href=p.img;
  $('#lbc').textContent=pad(p.n)+' / '+pad(reali())+'  ·  '+p.testo;
  $('#lb').hidden=false;document.body.style.overflow='hidden';
}
function chiudiLb(){$('#lb').hidden=true;$('#lbi').src='';document.body.style.overflow='';cur=-1;}
function vai(d){let n=cur+d;while(n>=0&&n<D.passi.length&&D.passi[n].tipo==='ripresa')n+=d;if(n>=0&&n<D.passi.length)apriLb(n);}
$('#lbo').innerHTML=svg('apri');$('#lbo').firstChild.style.cssText='width:20px;height:20px';
$('#lbo').addEventListener('click',e=>{const p=D.passi[cur];if(p&&p.img.startsWith('data:')){e.preventDefault();apriBlob(p.img);}});
$('#lbx').onclick=chiudiLb;
$('#lbp').onclick=()=>vai(-1);
$('#lbn').onclick=()=>vai(1);
$('#lbi').onclick=e=>{e.stopPropagation();e.target.classList.toggle('z');};
$('#lb').onclick=e=>{if(e.target.id==='lb')chiudiLb();};
document.addEventListener('keydown',e=>{
  if(cur>=0){
    if(e.key==='Escape')chiudiLb();
    else if(e.key==='ArrowRight')vai(1);
    else if(e.key==='ArrowLeft')vai(-1);
  }
});

/* ---- Cerca: parole, combinazioni e filtri su tutti i passi; clic = vai a quel passo ---- */
const NOMI_AZ=__AZIONI__;
/* un passo di testo si chiama «Digitato «…»» o «Digitato «…» e premuto Invio»: lo riconosco dal testo originale,
   così resta trovabile anche se hai cambiato la descrizione */
const RE_DIG=/^Digitato «([\s\S]*)»(?: e premuto ([^»]+))?$/;
const F={modo:'all',cs:false,dove:new Set(['desc','dig','fin']),azOff:new Set(),finOff:new Set(),da:null,a:null,mod:false,dig:false};
let tvAperto=false;
const piega=(t,cs)=>{const r=Array.from(t).map(c=>{const f=c.normalize('NFD').replace(/[\u0300-\u036f]/g,'');return f.length===1?f:c;}).join('');return cs?r:r.toLowerCase();};
const secondi=t=>{const m=/^(\d+):(\d+)(?::(\d+))?/.exec(t||'');return m?(+m[1])*3600+(+m[2])*60+(+(m[3]||0)):null;};
function vociTv(){
  const r=[];
  D.passi.forEach((p,i)=>{
    if(p.tipo==='ripresa'){r.push({sep:true,t:p.testo});return;}
    const orig=p.testo_originale||base.testi[i]||p.testo;
    const o=RE_DIG.exec(orig),c=o?(RE_DIG.exec(p.testo)||o):null;
    r.push({i:i,n:p.n,az:az(p),desc:p.testo,dig:c?c[1]:null,fine:c?(c[2]||''):'',ora:p.ora||'',sec:secondi(p.ora),fin:p.finestra||'',mod:p.testo!==orig});
  });
  return r;
}
function leggiQuery(testo){
  const q=testo.trim(),pos=[],neg=[];
  if(!q)return{pos:pos,neg:neg};
  if(F.modo==='frase'){pos.push(piega(q.replace(/^"([\s\S]*)"$/,'$1'),F.cs));return{pos:pos,neg:neg};}
  (q.match(/-?"[^"]*"|\S+/g)||[]).forEach(t=>{
    let n=false;
    if(t.length>1&&t[0]==='-'){n=true;t=t.slice(1);}
    t=t.replace(/^"|"$/g,'');
    if(t)(n?neg:pos).push(piega(t,F.cs));
  });
  return{pos:pos,neg:neg};
}
function filtriAttivi(){
  return (F.dove.size<3?1:0)+(F.azOff.size?1:0)+(F.finOff.size?1:0)+(F.da!==null||F.a!==null?1:0)+(F.mod?1:0)+(F.dig?1:0);
}
function passa(x,Q){
  if(F.azOff.has(x.az))return false;
  if(F.finOff.has(x.fin))return false;
  if(F.dig&&x.dig===null)return false;
  if((F.da!==null||F.a!==null)&&x.sec===null)return false;
  if(F.da!==null&&x.sec<F.da)return false;
  if(F.a!==null&&x.sec>F.a)return false;
  if(F.mod&&!x.mod)return false;
  if(!Q.pos.length&&!Q.neg.length)return true;
  const c=[];
  if(F.dove.has('desc'))c.push(x.desc);
  if(F.dove.has('dig')&&x.dig!==null)c.push(x.dig);
  if(F.dove.has('fin'))c.push(x.fin);
  const h=piega(c.join('\n'),F.cs);
  if(Q.neg.some(t=>h.includes(t)))return false;
  if(!Q.pos.length)return true;
  return F.modo==='any'?Q.pos.some(t=>h.includes(t)):Q.pos.every(t=>h.includes(t));
}
function evidenzia(el,testo,Q){
  const h=piega(testo,F.cs),iv=[];
  if(Q.pos.length&&h.length===testo.length){
    Q.pos.forEach(t=>{let k=0;while(t&&(k=h.indexOf(t,k))>=0){iv.push([k,k+t.length]);k+=t.length;}});
  }
  if(!iv.length){el.append(document.createTextNode(testo));return;}
  iv.sort((a,b)=>a[0]-b[0]);
  const m=[iv[0]];
  for(let k=1;k<iv.length;k++){const u=m[m.length-1];if(iv[k][0]<=u[1])u[1]=Math.max(u[1],iv[k][1]);else m.push(iv[k]);}
  let p=0;
  m.forEach(r=>{
    if(r[0]>p)el.append(document.createTextNode(testo.slice(p,r[0])));
    const e=document.createElement('mark');e.textContent=testo.slice(r[0],r[1]);el.append(e);p=r[1];
  });
  if(p<testo.length)el.append(document.createTextNode(testo.slice(p)));
}
function casella(testo,on,cambia,punto,conta,tit){
  const l=document.createElement('label');l.className='ck';if(tit)l.title=tit;
  const i=document.createElement('input');i.type='checkbox';i.checked=on;
  const bx=document.createElement('span');bx.className='bx';
  l.append(i,bx);
  if(punto){const d=document.createElement('span');d.className='pt';l.append(d);}
  const n=document.createElement('span');n.className='nm';n.textContent=testo;l.append(n);
  if(conta!==undefined){const e=document.createElement('em');e.className='cn';e.textContent=conta;l.append(e);}
  i.onchange=()=>cambia(i.checked);
  return l;
}
let tvAz=[],tvFin=[];
function costruisciFiltri(){
  const reali=vociTv().filter(x=>!x.sep);
  const conta=(f)=>{const m=new Map();reali.forEach(x=>{const k=f(x);m.set(k,(m.get(k)||0)+1);});return m;};
  const ca=conta(x=>x.az);
  tvAz=Object.keys(NOMI_AZ).filter(k=>k!=='ripresa'&&ca.has(k));
  [...F.azOff].forEach(k=>{if(!tvAz.includes(k))F.azOff.delete(k);});
  const C=$('#tvaz');C.textContent='';
  tvAz.forEach(k=>{
    const l=casella(NOMI_AZ[k],!F.azOff.has(k),on=>{if(on)F.azOff.delete(k);else F.azOff.add(k);disegnaTv();},true,ca.get(k));
    l.dataset.az=k;C.append(l);
  });
  const cf=conta(x=>x.fin);
  tvFin=[...cf.keys()].sort((a,b)=>cf.get(b)-cf.get(a)||a.localeCompare(b));
  [...F.finOff].forEach(k=>{if(!tvFin.includes(k))F.finOff.delete(k);});
  const q=$('#tvfq');q.hidden=tvFin.length<=8;if(q.hidden)q.value='';
  disegnaFinestre(cf);
  const nd=reali.filter(x=>x.dig!==null).length,nm=reali.filter(x=>x.mod).length;
  $('#tvdign').textContent=nd;$('#tvmodn').textContent=nm;
  $('#tvdig').checked=F.dig;$('#tvmod').checked=F.mod;
}
function disegnaFinestre(cf){
  if(!cf){cf=new Map();vociTv().filter(x=>!x.sep).forEach(x=>cf.set(x.fin,(cf.get(x.fin)||0)+1));}
  const L=$('#tvfin');L.textContent='';
  const q=piega($('#tvfq').value.trim(),false);
  tvFin.filter(f=>!q||piega(f||'senza finestra',false).includes(q)).forEach(f=>{
    L.append(casella(f||'(senza titolo)',!F.finOff.has(f),on=>{if(on)F.finOff.delete(f);else F.finOff.add(f);disegnaTv();},null,cf.get(f),f));
  });
  if(!L.children.length){const v=document.createElement('p');v.className='tv-vuoto';v.style.margin='8px 0';v.textContent='Nessuna finestra con questo nome.';L.append(v);}
}
function disegnaTv(){
  const Q=leggiQuery($('#tvq').value);
  const tutti=vociTv(),voci=tutti.filter(x=>!x.sep);
  const L=$('#tvl');L.textContent='';
  const nf=filtriAttivi();
  $('#tvfb').textContent=nf?'Filtri · '+nf:'Filtri';
  if(!voci.length){
    $('#tvn').textContent='';
    const v=document.createElement('p');v.className='tv-vuoto';
    v.textContent='Non ci sono passi da cercare.';L.append(v);return;
  }
  const attiva=!!(Q.pos.length||Q.neg.length||nf);
  let trovati=0,sep=null;
  tutti.forEach(x=>{
    if(x.sep){sep=x;return;}
    if(!passa(x,Q))return;
    if(sep&&!attiva){const s=document.createElement('div');s.className='tv-sep';s.textContent=sep.t;L.append(s);}
    sep=null;trovati++;
    const b=document.createElement('button');b.type='button';b.className='tv-r';b.dataset.az=x.az;
    const n=document.createElement('span');n.className='n';n.textContent=pad(x.n);
    const t=document.createElement('span');t.className='tv-t';
    if(x.dig!==null){
      t.classList.add('dig');evidenzia(t,x.dig,Q);
      if(x.fine){const f=document.createElement('i');f.textContent='  ⏎ '+x.fine;t.append(f);}
    }else evidenzia(t,x.desc,Q);
    const m=document.createElement('span');m.className='tv-m';
    m.append(document.createTextNode((NOMI_AZ[x.az]||'')+' · '+x.ora));
    if(x.fin){m.append(document.createTextNode(' · '));const w=document.createElement('span');evidenzia(w,x.fin,Q);m.append(w);}
    const c=document.createElement('span');c.className='ib tv-c';c.title='Copia il testo';c.innerHTML=svg('copia');
    const daCopiare=x.dig!==null?x.dig:x.desc;
    c.addEventListener('click',e=>{
      e.stopPropagation();
      const fatto=()=>{c.title='Copiato!';c.style.color='var(--ok)';setTimeout(()=>{c.title='Copia il testo';c.style.color='';},1200);};
      try{navigator.clipboard.writeText(daCopiare).then(fatto,()=>{});}catch(_){}
    });
    b.append(n,t,c,m);
    b.addEventListener('click',()=>vaiAlPasso(x.i));
    L.append(b);
  });
  $('#tvn').textContent=attiva?trovati+' di '+voci.length+' passi':(voci.length===1?'1 passo':voci.length+' passi');
  if(!trovati){
    const v=document.createElement('p');v.className='tv-vuoto';
    v.textContent=nf&&!$('#tvq').value.trim()?'Nessun passo corrisponde ai filtri.':'Nessun passo corrisponde alla ricerca.';L.append(v);
  }
}
function apriTv(){
  if(tvAperto||cur>=0||aperta())return;
  tvAperto=true;costruisciFiltri();disegnaTv();
  $('#tv').hidden=false;document.body.style.overflow='hidden';
  $('#tvq').focus();$('#tvq').select();
}
function chiudiTv(){
  if(!tvAperto)return;
  tvAperto=false;$('#tv').hidden=true;
  if(cur<0&&!aperta())document.body.style.overflow='';
}
function vaiAlPasso(i){
  chiudiTv();
  const el=document.querySelector('.passo[data-i="'+i+'"]');
  if(!el)return;
  el.scrollIntoView({behavior:'smooth',block:'center'});
  el.classList.remove('trovato');void el.offsetWidth;el.classList.add('trovato');
  setTimeout(()=>el.classList.remove('trovato'),2000);
}
function azzeraFiltri(){
  F.dove=new Set(['desc','dig','fin']);F.azOff.clear();F.finOff.clear();F.da=F.a=null;F.mod=false;F.dig=false;
  $('#tvda').value='';$('#tvaa').value='';$('#tvfq').value='';
  document.querySelectorAll('#tvd [data-d]').forEach(b=>b.checked=true);
  costruisciFiltri();disegnaTv();
}
$('#btvi').innerHTML=svg('cerca');
$('#btv').onclick=apriTv;
$('#tvx').onclick=chiudiTv;
$('#tv').addEventListener('click',e=>{if(e.target.id==='tv')chiudiTv();});
$('#tvq').addEventListener('input',disegnaTv);
document.querySelectorAll('#tvm [data-m]').forEach(b=>b.onclick=()=>{
  F.modo=b.dataset.m;
  document.querySelectorAll('#tvm [data-m]').forEach(x=>x.setAttribute('aria-pressed',x===b?'true':'false'));
  disegnaTv();
});
$('#tvcs').onclick=()=>{F.cs=!F.cs;$('#tvcs').setAttribute('aria-pressed',F.cs?'true':'false');disegnaTv();};
$('#tvfb').onclick=()=>{const f=$('#tvf');f.classList.toggle('aperto');$('#tvfb').setAttribute('aria-expanded',f.classList.contains('aperto')?'true':'false');};
document.querySelectorAll('#tvd [data-d]').forEach(b=>b.onchange=()=>{
  const k=b.dataset.d;
  if(b.checked)F.dove.add(k);
  else{if(F.dove.size===1){b.checked=true;return;}F.dove.delete(k);}  // almeno un posto dove cercare
  disegnaTv();
});
document.querySelectorAll('.tv-tn [data-g]').forEach(b=>b.onclick=()=>{
  const tutte=b.dataset.t==='1',g=b.dataset.g;
  if(g==='az'){F.azOff=tutte?new Set():new Set(tvAz);costruisciFiltri();}
  else{F.finOff=tutte?new Set():new Set(tvFin);costruisciFiltri();}
  disegnaTv();
});
$('#tvfq').oninput=()=>disegnaFinestre();
$('#tvdig').onchange=()=>{F.dig=$('#tvdig').checked;disegnaTv();};
$('#tvda').oninput=()=>{F.da=secondi($('#tvda').value);disegnaTv();};
$('#tvaa').oninput=()=>{const s=secondi($('#tvaa').value);F.a=s===null?null:s+59;disegnaTv();};
$('#tvmod').onchange=()=>{F.mod=$('#tvmod').checked;disegnaTv();};
$('#tvres').onclick=azzeraFiltri;
$('#tvq').addEventListener('keydown',e=>{
  if(e.key==='Enter'){const b=document.querySelector('#tvl .tv-r');if(b)b.click();}
  else if(e.key==='ArrowDown'){const b=document.querySelector('#tvl .tv-r');if(b){e.preventDefault();b.focus();}}
});
$('#tvl').addEventListener('keydown',e=>{
  if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;
  const t=[...document.querySelectorAll('#tvl .tv-r')],k=t.indexOf(document.activeElement);
  if(k<0)return;e.preventDefault();
  if(e.key==='ArrowDown'){if(t[k+1])t[k+1].focus();}
  else if(k>0)t[k-1].focus();else $('#tvq').focus();
});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&tvAperto){e.preventDefault();chiudiTv();}
  else if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==='k'){e.preventDefault();apriTv();}
});

/* ---- stampa e salva: anteprima impaginata, scelta dei passi, opzioni ---- */
const CARTE={a4:[793,1122],letter:[816,1056]};   /* px a 96 dpi, arrotondati per difetto: niente pagina bianca in più */
const MARG={s:24,n:48,l:72};
const S0={carta:'a4',orient:'v',margini:'n',per:'auto',imm:'g',titolo:true,descr:true,meta:true,shot:true,num:true,bianco:true};
const S=Object.assign({},S0);
try{const j=JSON.parse(localStorage.getItem('stampa')||'{}');for(const k in S0)if(typeof j[k]===typeof S0[k])S[k]=j[k];}catch(e){}
const SEL=new Set();
let selInit=false,zm=null,tok=0,tim=0,quanti=0;
const indiciReali=()=>D.passi.map((p,i)=>i).filter(i=>D.passi[i].tipo!=='ripresa');
const salvaS=()=>{try{localStorage.setItem('stampa',JSON.stringify(S));}catch(e){}};
const aperta=()=>document.body.classList.contains('sp');

function sincro(){
  document.querySelectorAll('#stampa .seg').forEach(g=>g.querySelectorAll('button').forEach(b=>b.classList.toggle('on',String(S[g.dataset.k])===b.dataset.v)));
  document.querySelectorAll('#stampa input[data-k]').forEach(c=>{c.checked=!!S[c.dataset.k];});
  $('#rimm').style.display=S.per==='auto'?'':'none';
}
function popolaLista(){
  const L=$('#lp');L.textContent='';
  D.passi.forEach((p,i)=>{
    if(p.tipo==='ripresa')return;
    const l=document.createElement('label');
    const c=document.createElement('input');c.type='checkbox';c.checked=SEL.has(i);c.dataset.i=i;
    c.onchange=()=>{c.checked?SEL.add(i):SEL.delete(i);pianifica();};
    const im=document.createElement('img');im.loading='lazy';im.src=p.img;im.alt='';
    const s=document.createElement('span');s.textContent=pad(p.n)+'  '+p.testo;s.title=p.testo;
    l.append(c,im,s);L.append(l);
  });
}
function scegliTutti(si){
  SEL.clear();if(si)indiciReali().forEach(i=>SEL.add(i));
  document.querySelectorAll('#lp input').forEach(c=>{c.checked=si;});
  pianifica();
}
function apriStampa(){
  if(!selInit){indiciReali().forEach(i=>SEL.add(i));selInit=true;}
  popolaLista();sincro();
  document.body.classList.add('sp');
  zm=null;pianifica(0);
}
function chiudiStampa(){document.body.classList.remove('sp');tok++;$('#fogli').textContent='';$('#misura').textContent='';}
function pianifica(ms){clearTimeout(tim);$('#sps').disabled=true;tim=setTimeout(costruisci,ms===undefined?200:ms);}

function applicaZoom(){
  const F=$('#fogli'),pg=F.firstElementChild;if(!pg)return;
  const adatta=Math.min(1,Math.max(.2,($('#pnv').clientWidth-36)/parseFloat(pg.style.width)));
  const z=zm||adatta;F.style.zoom=z;$('#zv').textContent=Math.round(z*100)+'%';
}
function cambiaZoom(f){const F=$('#fogli');zm=Math.min(2.5,Math.max(.2,(parseFloat(F.style.zoom)||1)*f));applicaZoom();}

async function costruisci(){
  const mio=++tok;
  let [W,H]=CARTE[S.carta];if(S.orient==='o')[W,H]=[H,W];
  const m=MARG[S.margini],cw=W-2*m,GAP=14,ch=H-2*m-(S.num?22:0);
  $('#pgstyle').textContent='@page{size:'+(S.carta==='a4'?'A4':'letter')+(S.orient==='o'?' landscape':'')+';margin:0}';

  /* elementi: un blocco per passo (con la riga «ripresa» in testa, se c'è) */
  const mis=$('#misura');mis.textContent='';mis.style.width=cw+'px';
  const fisso=S.per!=='auto';
  const els=[];let rip=null;
  D.passi.forEach((p,i)=>{
    if(p.tipo==='ripresa'){rip=p.testo;return;}
    if(!SEL.has(i))return;
    const d=document.createElement('div');d.className='pb';d.dataset.az=az(p);
    if(rip){const r=document.createElement('div');r.className='prip';r.textContent=rip;d.append(r);rip=null;}
    const h=document.createElement('div');h.className='pbh';
    const n=document.createElement('div');n.className='pn';n.textContent=pad(p.n);
    const t=document.createElement('div');t.style.minWidth='0';
    if(S.descr){const x=document.createElement('p');x.className='pd';x.textContent=p.testo;t.append(x);}
    if(S.meta){const x=document.createElement('p');x.className='pm';x.textContent=p.ora+(p.finestra?' · '+p.finestra:'');t.append(x);}
    h.append(n,t);d.append(h);
    if(S.shot){
      const w=document.createElement('div');w.className='pim';
      const im=document.createElement('img');im.src=p.img;im.alt='';
      if(!fisso)im.style.width={g:'100%',m:'75%',p:'50%'}[S.imm];
      w.append(im);d.append(w);
    }
    els.push(d);
  });
  quanti=els.length;
  $('#spn').textContent=quanti+' di '+indiciReali().length+' selezionati';

  const head=document.createElement('div');head.className='ph';
  const h1=document.createElement('h1');h1.textContent=D.titolo;
  const sub=document.createElement('div');sub.className='sub';
  let dt=D.creato;try{dt=new Date(D.creato).toLocaleString('it-IT',{dateStyle:'long',timeStyle:'short'});}catch(e){}
  sub.textContent=reali()+' passi · '+dt;
  head.append(h1,sub);

  if(S.titolo)mis.append(head);
  els.forEach(e=>mis.append(e));
  if(!fisso)await Promise.all([...mis.querySelectorAll('img')].map(i=>i.decode?i.decode().catch(()=>{}):0));
  if(mio!==tok)return;

  /* impaginazione */
  const pagine=[];let cur=null,usato=0;
  const nuova=()=>{cur=[];pagine.push(cur);usato=0;};
  nuova();
  if(S.titolo){cur.push(head);usato=head.offsetHeight+GAP;}
  if(!fisso){
    els.forEach(e=>{
      let h=e.offsetHeight;
      if(h>ch){  /* più alto di una pagina: rimpicciolisco l'immagine */
        const im=e.querySelector('img');
        if(im){const extra=h-im.offsetHeight;im.style.width='auto';im.style.maxHeight=Math.max(60,ch-extra-4)+'px';h=e.offsetHeight;}
      }
      const vuota=cur.length===0||(cur.length===1&&cur[0]===head);
      if(!vuota&&usato+h>ch)nuova();
      cur.push(e);usato+=h+GAP;
    });
  }else{
    const N=+S.per;let k=0,primo=true;
    while(k<els.length){
      if(!primo)nuova();
      const av=ch-(primo&&S.titolo?head.offsetHeight+GAP:0);
      const sh=Math.max(60,Math.floor((av-GAP*(N-1))/N));
      for(let j=0;j<N&&k<els.length;j++,k++){els[k].classList.add('fx');els[k].style.height=sh+'px';cur.push(els[k]);}
      primo=false;
    }
  }

  const F=$('#fogli');F.textContent='';
  if(!quanti&&!S.titolo){F.textContent='';mis.textContent='';$('#spi').textContent='Nessun passo selezionato.';$('#sps').disabled=true;return;}
  const tot=pagine.length;
  pagine.forEach((blocchi,pi)=>{
    const pg=document.createElement('div');pg.className='foglio'+(S.bianco?'':' tema');
    pg.style.cssText='width:'+W+'px;height:'+H+'px;padding:'+m+'px';
    const fc=document.createElement('div');fc.className='fc';
    blocchi.forEach(b=>fc.append(b));pg.append(fc);
    if(S.num){
      const f=document.createElement('div');f.className='pf';
      f.style.cssText='left:'+m+'px;right:'+m+'px;bottom:'+Math.max(8,Math.round(m/2.5))+'px';
      const a=document.createElement('span');a.className='pft';a.textContent=D.titolo;
      const b=document.createElement('span');b.textContent='Pagina '+(pi+1)+' di '+tot;
      f.append(a,b);pg.append(f);
    }
    F.append(pg);
  });
  mis.textContent='';
  applicaZoom();
  $('#spi').textContent=quanti+(quanti===1?' passo':' passi')+' · '+tot+(tot===1?' pagina':' pagine');
  $('#sps').disabled=!quanti;
}

function esportaMd(){
  const r=['# '+D.titolo,''];let rip=null;
  D.passi.forEach((p,i)=>{
    if(p.tipo==='ripresa'){rip=p.testo;return;}
    if(!SEL.has(i))return;
    if(rip){r.push('_'+rip+'_','');rip=null;}
    r.push('## '+pad(p.n)+(S.descr?'. '+p.testo.replace(/\s+/g,' '):''));
    if(S.meta)r.push(p.ora+(p.finestra?' · '+p.finestra:''));
    if(S.shot&&!p.img.startsWith('data:'))r.push('','![Passo '+p.n+']('+p.img+')');
    r.push('');
  });
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([r.join('\n')],{type:'text/markdown;charset=utf-8'}));
  a.download=(D.titolo.replace(/[<>:"\/\\|?*\x00-\x1f]/g,'_').trim()||'progetto')+'.md';
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),5000);   /* niente resti in memoria */
}

document.querySelectorAll('#stampa .seg button').forEach(b=>b.onclick=()=>{S[b.parentNode.dataset.k]=b.dataset.v;salvaS();sincro();pianifica();});
document.querySelectorAll('#stampa input[data-k]').forEach(c=>c.onchange=()=>{S[c.dataset.k]=c.checked;salvaS();pianifica();});
$('#spt').onclick=()=>scegliTutti(true);
$('#spz').onclick=()=>scegliTutti(false);
$('#spx').onclick=chiudiStampa;
$('#sps').onclick=()=>{if(quanti)print();};
$('#spm').onclick=()=>{if(quanti)esportaMd();};
$('#zm').onclick=()=>cambiaZoom(1/1.2);
$('#zp').onclick=()=>cambiaZoom(1.2);
$('#za').onclick=()=>{zm=null;applicaZoom();};
window.addEventListener('resize',()=>{if(aperta())applicaZoom();});
document.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&e.key.toLowerCase()==='p'&&!aperta()){e.preventDefault();apriStampa();return;}
  if(e.key==='Escape'&&aperta()&&cur<0)chiudiStampa();
});

const _lg=document.querySelector('img.logo'),_fv=document.getElementById('fav');
if(_lg&&_fv)_fv.href=_lg.src;  /* stessa immagine del logo: niente copia in più nel file */
render();
</script>
</body>
</html>
"""


def genera_html(cartella: Path, titolo: str, steps: list, nome_modo: str, creato: str,
                out: Path | None = None, incorpora: bool = False, versione: str | None = None) -> Path:
    """Scrive la pagina del progetto. Con incorpora=True le immagini finiscono dentro la pagina (file unico)."""
    if incorpora:
        steps = [dict(st, img=_img_in_base64(Path(cartella), st["img"])) if st.get("img") else st for st in steps]
    if LINGUA != "it":   # nell'altra lingua anche le frasi dei passi («Clic sinistro», «Digitato…») si traducono
        steps = [dict(st, testo=tr(st["testo"])) if isinstance(st.get("testo"), str) else st for st in steps]
    dati = {"progetto": Path(cartella).name, "titolo": titolo, "creato": creato,
            "modalita": tr(nome_modo), "versione": tr(versione) if versione else versione, "passi": steps}
    json_dati = json.dumps(dati, ensure_ascii=False).replace("<", "\\u003c")
    blocco = f'<!--DATI--><script id="dati" type="application/json">{json_dati}</script><!--/DATI-->'
    logo = logo_base64()
    favicon = '<link id="fav" rel="icon" href="data:,">' if logo else ""
    img_logo = f'<img class="logo" alt="" src="data:image/png;base64,{logo}">' if logo else ""
    tema = TEMA_HTML if TEMA_HTML in ("scuro", "chiaro") else "scuro"
    colori_css = "\n".join(
        f".passo[data-az={k}],.pb[data-az={k}],.tv-r[data-az={k}],.chip[data-az={k}],.ck[data-az={k}]{{--az:#{r:02x}{g:02x}{b:02x}}}"
        for k, (_nome, (r, g, b)) in AZIONI.items())
    pagina = (tr_html(HTML_TEMPLATE)
              .replace("__TEMA__", tema)
              .replace("__TITOLO__", html.escape(titolo))
              .replace("__FAVICON__", favicon)
              .replace("__LOGO__", img_logo)
              .replace("__COLORI_CSS__", colori_css)
              .replace("__AZIONI__", json.dumps({k: tr(v[0]) for k, v in AZIONI.items()}, ensure_ascii=False))
              .replace("__DATI__", blocco))
    out = Path(out) if out else Path(cartella) / "index.html"
    scrivi_testo_atomico(out, pagina)
    return out


_MIME_IMG = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def _img_in_base64(cartella: Path, rel: str) -> str:
    f = Path(cartella) / rel
    mime = _MIME_IMG.get(f.suffix.lower(), "image/jpeg")
    return f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode("ascii")


def esporta_unico(d: Path, dest: Path | None = None) -> Path:
    """Crea un solo file HTML con le immagini di QUEL progetto dentro (accanto al progetto, se non scegli dove)."""
    d = Path(d)
    dati = json.loads((d / "passi.json").read_text(encoding="utf-8"))
    dest = Path(dest) if dest else unique_path(d.parent / f"{d.name}_unico.html")
    return genera_html(d, dati.get("titolo") or d.name, dati.get("passi", []),
                       dati.get("modalita", ""), dati.get("creato", ""), out=dest, incorpora=True,
                       versione=dati.get("versione"))


# --------------------------------------------------------------------------
# Guida e report per le segnalazioni
# --------------------------------------------------------------------------
GUIDA_FILE = "guida.html"


DEMO_FILE = "demo.html"


def apri_pagina(nome: str, ancora: str = "") -> bool:
    """Apre una pagina HTML inclusa nell'exe (guida, demo) nel browser predefinito, se serve già sul punto giusto."""
    try:
        if LINGUA == "en" and risorsa(nome.replace(".html", "_en.html")).is_file():
            nome = nome.replace(".html", "_en.html")      # la versione inglese, se c'è
        f = risorsa(nome)
        if not f.is_file():
            return False
        return bool(webbrowser.open(f.as_uri() + (f"#{ancora}" if ancora else "")))
    except Exception:
        return False


def apri_guida(ancora: str = "") -> bool:
    return apri_pagina(GUIDA_FILE, ancora)


def apri_demo(ancora: str = "") -> bool:
    return apri_pagina(DEMO_FILE, ancora)


def _anonimizza(testo: str) -> str:
    for valore, sostituto in ((str(Path.home()), "~"), (os.environ.get("USERNAME", ""), "utente")):
        if valore:
            testo = testo.replace(valore, sostituto)
    return testo


def crea_report(cfg: dict, barra_nascosta=None) -> Path:
    """Crea un file di testo con dati tecnici utili per risolvere un errore.
    Niente screenshot, niente testo digitato, niente percorsi personali."""
    righe = [f"REPORT - {APP} {VERSION}",
             f"Creato: {datetime.datetime.now().isoformat(timespec='seconds')}",
             f"Sistema: {platform.platform()} ({platform.version()})",
             f"Python: {sys.version.split()[0]}  |  exe PyInstaller: {'sì' if getattr(sys, 'frozen', False) else 'no'}",
             f"Tk: {tk.TkVersion}"]
    try:
        with mss.mss() as sct:
            for i, m in enumerate(sct.monitors):
                nome = "tutti gli schermi" if i == 0 else f"schermo {i}"
                righe.append(f"Monitor ({nome}): {m['width']}x{m['height']} a ({m['left']}, {m['top']})")
    except Exception as e:
        righe.append(f"Monitor: errore nel leggerli ({e!r})")
    stato = {None: "non verificato", True: "sì", False: "no (non supportato o fallito)"}[barra_nascosta]
    righe.append(f"Barra nascosta dagli screenshot: {stato}")
    sicuro = {k: v for k, v in cfg.items() if k not in ("cartella_radice", "sezione_corrente")}
    righe += ["", "IMPOSTAZIONI (senza percorsi)", json.dumps(sicuro, ensure_ascii=False, indent=2), "",
              "ULTIME RIGHE DEL LOG"]
    try:
        righe += LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-200:] or ["(vuoto)"]
    except OSError:
        righe.append("(nessun log)")
    testo = _anonimizza("\n".join(righe)) + "\n"

    cartella = Path.home() / "Desktop"
    if not cartella.is_dir():
        cartella = Path.home()
    for vecchio in cartella.glob("report_registratore_*.txt"):  # i report di più di 14 giorni fa non servono più
        try:
            if time.time() - vecchio.stat().st_mtime > 14 * GIORNO:
                vecchio.unlink()
        except OSError:
            pass
    nome = f"report_registratore_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
    percorso = unique_path(cartella / nome)
    with open(percorso, "xb") as f:
        f.write(testo.encode("utf-8"))
    return percorso


# --------------------------------------------------------------------------
# Grafica: sfondo sfumato, bottoni e campi arrotondati (disegnati con Pillow)
# --------------------------------------------------------------------------
SS = 3  # supersampling: bordi arrotondati senza scalini


def _rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def _mix(a, b, t: float):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def sfumatura(w: int, h: int, colori, verticale=True) -> Image.Image:
    n = len(colori) - 1
    lung = max(h if verticale else w, 2)
    riga = Image.new("RGB", (1, lung) if verticale else (lung, 1))
    for i in range(lung):
        u = i / (lung - 1) * n
        j = min(int(u), n - 1)
        riga.putpixel((0, i) if verticale else (i, 0), _mix(colori[j], colori[j + 1], u - j))
    return riga.resize((w, h), Image.Resampling.NEAREST)


def img_sfondo(w: int, h: int, t: dict) -> Image.Image:
    base = sfumatura(w, h, [_rgb(c) for c in t["grad"]], True)
    for colore, alpha, cx, cy, diam in t["bagliori"]:
        d = max(8, int(max(w, h) * diam))
        # il gradiente radiale di Pillow arriva a ~180 sul bordo del quadrato: lo porto a zero li'
        m = Image.radial_gradient("L").resize((d, d), Image.Resampling.BICUBIC)
        m = m.point(lambda v, a=alpha: int(max(0.0, 1 - v / 180) ** 2 * 255 * a))
        mask = Image.new("L", (w, h), 0)
        mask.paste(m, (int(w * cx - d / 2), int(h * cy - d / 2)))
        base.paste(Image.new("RGB", (w, h), _rgb(colore)), (0, 0), mask)
    return base.convert("RGBA")


def _capa_rr(w: int, h: int, r: int, fill=None, outline=None, ancho=1) -> Image.Image:
    capa = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    if fill is None and not outline:  # senza colori Pillow disegnerebbe comunque un contorno bianco
        return capa.resize((w, h), Image.Resampling.LANCZOS)
    kw = {"width": ancho * SS} if outline else {}
    ImageDraw.Draw(capa).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=r * SS,
                                           fill=fill, outline=outline, **kw)
    return capa.resize((w, h), Image.Resampling.LANCZOS)


def rr_su(base: Image.Image, box, r: int, fill=None, outline=None, ancho=1) -> None:
    x0, y0, x1, y1 = box
    base.alpha_composite(_capa_rr(x1 - x0, y1 - y0, r, fill, outline, ancho), (x0, y0))


def img_bottone(w: int, h: int, r: int, c1, c2) -> Image.Image:
    """Bottone pieno con sfumatura orizzontale c1 -> c2 e un leggero riflesso in alto."""
    img = sfumatura(w, h, [c1, c2], verticale=False).convert("RGBA")
    mask = _capa_rr(w, h, r, fill=(255, 255, 255, 255)).getchannel("A")
    luce = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    ImageDraw.Draw(luce).rectangle([0, 0, w, h // 2], fill=(255, 255, 255, 34))
    luce.putalpha(ImageChops.multiply(luce.getchannel("A"), mask))
    img.putalpha(mask)
    img.alpha_composite(luce)
    return img


def icona_default(n: int = 512) -> Image.Image:
    """Icona di riserva (quando non c'e' icon.png): fondo grigio-blu, foglio sfumato blu-magenta, pallino rosso."""
    s = n * 2
    im = Image.new("RGB", (s, s), (41, 56, 76))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = int(s * .24), int(s * .24), int(s * .76), int(s * .76)
    w, h = x1 - x0, y1 - y0
    foglio = Image.linear_gradient("L").resize((w, h)).transpose(Image.Transpose.ROTATE_90)
    blu, magenta = Image.new("RGB", (w, h), (14, 70, 254)), Image.new("RGB", (w, h), (240, 61, 239))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=int(s * .07), fill=255)
    im.paste(Image.composite(magenta, blu, foglio), (x0, y0), mask)
    for i, frac in enumerate((1.0, .62, .38)):
        y = y0 + int(h * (.22 + i * .2))
        d.rounded_rectangle([x0 + int(w * .16), y, x0 + int(w * (.16 + .68 * frac)), y + int(s * .016)],
                            radius=int(s * .008), fill="white")
    cx, cy, r = int(s * .70), int(s * .69), int(s * .095)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 77, 90))
    return im.resize((n, n), Image.Resampling.LANCZOS).convert("RGBA")


def icona_pil(dim: int) -> Image.Image:
    """icon.png (o quella di riserva) con gli angoli arrotondati, grande dim x dim."""
    try:
        im = Image.open(risorsa("icon.png")).convert("RGBA")
        im = ImageOps.fit(im, (512, 512), Image.Resampling.LANCZOS)
    except Exception:
        im = icona_default(512)
    if im.getpixel((2, 2))[3] > 200:  # angoli pieni: la arrotondo io (se sono gia' trasparenti, lascio com'e')
        mask = _capa_rr(512, 512, 112, fill=(255, 255, 255, 255)).getchannel("A")
        im.putalpha(ImageChops.multiply(im.getchannel("A"), mask))
    return im.resize((dim, dim), Image.Resampling.LANCZOS)


def _disco_luce(base: Image.Image, cx, cy, r, c1, c2, riempi, rim=1.0) -> None:
    """Grande cerchio sfumato (solo la parte che entra nell'immagine): bordo luminoso blu -> viola e riempimento tenue."""
    W, H = base.size
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(1.3))                   # bordo morbido, senza scalini
    sfuma = m.filter(ImageFilter.GaussianBlur(max(2, r * 0.07)))
    alone = ImageChops.subtract(m, sfuma)                         # luce solo appena dentro il bordo
    sottile = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(3)))
    grad = sfumatura(W, H, [c1, c2], verticale=False).convert("RGBA")
    a = alone.point(lambda v: min(255, int(v * 0.9 * rim)))
    a = ImageChops.add(a, m.point(lambda v: int(v * riempi)))
    a = ImageChops.add(a, sottile.point(lambda v: int(v * 0.8 * rim)))
    grad.putalpha(a)
    base.alpha_composite(grad)


def img_sfondo_benvenuto(w: int, h: int) -> Image.Image:
    """Sfondo del benvenuto: blu notte con due grandi curve luminose (in alto a destra e in basso a sinistra)."""
    f = 2
    W, H = max(8, w // f), max(8, h // f)
    base = sfumatura(W, H, [(5, 8, 28), (7, 11, 40), (9, 14, 52)], True).convert("RGBA")
    _disco_luce(base, W * 1.08, -H * 0.55, H * 0.80, (40, 90, 255), (170, 70, 255), 0.05)
    _disco_luce(base, W * 0.0, H * 1.55, H * 0.76, (30, 80, 255), (90, 90, 255), 0.22, 0.8)
    return base.resize((w, h), Image.Resampling.BICUBIC).convert("RGB")


def _font_pil(grassetto=True, dim=100):
    nomi = (("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if grassetto
            else ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"))
    for nome in nomi:
        try:
            return ImageFont.truetype(nome, dim)
        except OSError:
            continue
    return None


def img_testo_sfumato(testo: str, larg: int, c1, c2):
    """Testo con colore che passa da c1 a c2, largo larg pixel. None se non c'e' un carattere adatto."""
    f = _font_pil(True, 100)
    if f is None:
        return None
    w0 = max(1, int(f.getlength(testo)))
    f = _font_pil(True, max(8, int(100 * larg / w0)))
    asc, disc = f.getmetrics()
    W, H = int(f.getlength(testo)) + 4, asc + disc + 4
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).text((2, 2), testo, font=f, fill=255)
    im = sfumatura(W, H, [c1, c2], verticale=False).convert("RGBA")
    im.putalpha(m)
    return im


def img_logo_benvenuto(d: int) -> Image.Image:
    """L'icona con un bordo sottile e un alone viola morbido intorno."""
    pad = int(d * 0.4)
    out = Image.new("RGBA", (d + 2 * pad, d + 2 * pad), (0, 0, 0, 0))
    alone = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(alone).rounded_rectangle([pad, pad, pad + d, pad + d], radius=int(d * 0.22), fill=(110, 70, 255, 120))
    out.alpha_composite(alone.filter(ImageFilter.GaussianBlur(pad * 0.45)))
    out.alpha_composite(icona_pil(d), (pad, pad))
    out.alpha_composite(_capa_rr(d, d, int(d * 0.22), None, (120, 130, 255, 170), 2), (pad, pad))
    return out


def img_bandiera(codice: str, h: int) -> Image.Image:
    """Piccola bandiera disegnata (3:2, angoli arrotondati): «it» tricolore, «en» Union Jack. Niente file da copiare."""
    S = 6
    H = h * S
    W = int(H * 1.5)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if codice == "it":
        t = W // 3
        d.rectangle([0, 0, t, H], fill=(0, 146, 70, 255))
        d.rectangle([t, 0, 2 * t, H], fill=(246, 246, 246, 255))
        d.rectangle([2 * t, 0, W, H], fill=(206, 43, 55, 255))
    else:
        d.rectangle([0, 0, W, H], fill=(1, 33, 105, 255))
        for a, b in (((0, 0), (W, H)), ((0, H), (W, 0))):
            d.line([a, b], fill=(255, 255, 255, 255), width=int(H * 0.22))
        for a, b in (((0, 0), (W, H)), ((0, H), (W, 0))):
            d.line([a, b], fill=(200, 16, 46, 255), width=int(H * 0.08))
        d.rectangle([0, H * 0.5 - H * 0.17, W, H * 0.5 + H * 0.17], fill=(255, 255, 255, 255))
        d.rectangle([W * 0.5 - H * 0.17, 0, W * 0.5 + H * 0.17, H], fill=(255, 255, 255, 255))
        d.rectangle([0, H * 0.5 - H * 0.1, W, H * 0.5 + H * 0.1], fill=(200, 16, 46, 255))
        d.rectangle([W * 0.5 - H * 0.1, 0, W * 0.5 + H * 0.1, H], fill=(200, 16, 46, 255))
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, W - 1, H - 1], radius=int(H * 0.14), fill=255)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, W - 1, H - 1], radius=int(H * 0.14), outline=(255, 255, 255, 70), width=S)
    return im.resize((W // S, h), Image.Resampling.LANCZOS)


def img_icona_benv(nome: str, dim: int, colore=(255, 255, 255)) -> Image.Image:
    """Icone dei pulsanti del benvenuto: play, demo (schermo con play), libro."""
    S = 8
    n = dim * S
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = n / 24.0
    col = tuple(colore[:3]) + (255,)
    sp = max(2, int(round(1.9 * u)))

    def P(*pts):
        return [(x * u, y * u) for x, y in pts]
    if nome == "play":
        d.polygon(P((6.5, 3.5), (20.5, 12), (6.5, 20.5)), fill=col)
        d.line(P((6.5, 3.5), (20.5, 12), (6.5, 20.5), (6.5, 3.5)), fill=col, width=int(1.6 * u), joint="curve")
    elif nome == "demo":
        d.rounded_rectangle([2.5 * u, 3.5 * u, 21.5 * u, 16.5 * u], radius=2.2 * u, outline=col, width=sp)
        d.polygon(P((10, 7.3), (15, 10), (10, 12.7)), fill=col)
        d.line(P((12, 16.5), (12, 20)), fill=col, width=sp)
        d.line(P((8, 20.2), (16, 20.2)), fill=col, width=sp)
    elif nome == "globo":
        d.ellipse([3 * u, 3 * u, 21 * u, 21 * u], outline=col, width=sp)
        d.ellipse([8.2 * u, 3 * u, 15.8 * u, 21 * u], outline=col, width=max(2, sp // 2 + 1))
        d.line(P((3, 12), (21, 12)), fill=col, width=max(2, sp // 2 + 1))
    elif nome == "spunta":
        d.line(P((5, 12.5), (10, 17.5), (19, 7)), fill=col, width=sp, joint="curve")
    elif nome == "giu":
        d.line(P((6, 9.5), (12, 15.5), (18, 9.5)), fill=col, width=sp, joint="curve")
    else:  # libro aperto
        d.line(P((12, 6.5), (9, 4.8), (3, 4.8), (3, 18.2), (9, 18.2), (12, 19.8), (15, 18.2), (21, 18.2), (21, 4.8),
                 (15, 4.8), (12, 6.5)), fill=col, width=sp, joint="curve")
        d.line(P((12, 6.5), (12, 19.8)), fill=col, width=sp)
    return im.resize((dim, dim), Image.Resampling.LANCZOS)



def img_icona_imp(nome: str, dim: int, colore=(255, 255, 255)) -> Image.Image:
    """Icone delle Impostazioni (bianche, dentro il tondo colorato) e frecce di navigazione."""
    S = 8
    n = dim * S
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = n / 24.0
    col = tuple(colore[:3]) + (255,)
    sp = max(2, int(round(1.9 * u)))

    def P(*pts):
        return [(x * u, y * u) for x, y in pts]
    if nome == "indietro":
        d.line(P((14.5, 5.5), (8, 12), (14.5, 18.5)), fill=col, width=int(2.2 * u), joint="curve")
    elif nome == "avanti":
        d.line(P((9, 5.5), (15.5, 12), (9, 18.5)), fill=col, width=int(2.2 * u), joint="curve")
    elif nome == "spunta":
        d.line(P((4.5, 12.5), (9.8, 17.8), (19.5, 6.5)), fill=col, width=int(2.4 * u), joint="curve")
    elif nome == "agg":    # freccia verso il basso dentro un vassoio
        d.line(P((12, 3.5), (12, 14.5)), fill=col, width=sp)
        d.line(P((7.5, 10.5), (12, 15), (16.5, 10.5)), fill=col, width=sp, joint="curve")
        d.line(P((4.5, 15.5), (4.5, 19.5), (19.5, 19.5), (19.5, 15.5)), fill=col, width=sp, joint="curve")
    elif nome == "rec":    # pallino di registrazione dentro un cerchio
        d.ellipse([3.5 * u, 3.5 * u, 20.5 * u, 20.5 * u], outline=col, width=sp)
        d.ellipse([8 * u, 8 * u, 16 * u, 16 * u], fill=col)
    elif nome == "img":    # cornice con sole e montagne
        d.rounded_rectangle([3 * u, 4.5 * u, 21 * u, 19.5 * u], radius=2.6 * u, outline=col, width=sp)
        d.ellipse([7 * u, 8 * u, 10.2 * u, 11.2 * u], fill=col)
        d.line(P((3.8, 17), (9.5, 12.5), (13, 15.5), (15.5, 13.2), (20.2, 17.5)), fill=col, width=sp, joint="curve")
    elif nome == "tema":   # cerchio metà pieno (chiaro/scuro)
        d.ellipse([3.5 * u, 3.5 * u, 20.5 * u, 20.5 * u], outline=col, width=sp)
        d.pieslice([3.5 * u, 3.5 * u, 20.5 * u, 20.5 * u], 90, 270, fill=col)
    elif nome == "cartelle":
        d.line(P((3, 5.5), (9.5, 5.5), (11.5, 8.5), (21, 8.5), (21, 19.5), (3, 19.5), (3, 5.5)), fill=col, width=sp, joint="curve")
    elif nome == "avvisi":  # campanella
        d.line(P((5, 17.5), (7, 15.5), (7, 11), (8.2, 7.8), (10.4, 6.2), (12, 5.8), (13.6, 6.2), (15.8, 7.8), (17, 11),
                 (17, 15.5), (19, 17.5), (5, 17.5)), fill=col, width=sp, joint="curve")
        d.line(P((12, 3.6), (12, 5.8)), fill=col, width=sp)
        d.line(P((10, 20.4), (14, 20.4)), fill=col, width=sp)
    else:                   # demo: schermo con play
        d.rounded_rectangle([2.5 * u, 3.5 * u, 21.5 * u, 16.5 * u], radius=2.2 * u, outline=col, width=sp)
        d.polygon(P((10, 7.3), (15, 10), (10, 12.7)), fill=col)
        d.line(P((12, 16.5), (12, 20)), fill=col, width=sp)
        d.line(P((8, 20.2), (16, 20.2)), fill=col, width=sp)
    return im.resize((dim, dim), Image.Resampling.LANCZOS)


def img_pallino_imp(nome: str, dim: int, colori) -> Image.Image:
    """Tondo con sfumatura diagonale e l'icona bianca al centro (come le righe delle impostazioni del telefono)."""
    S = 4
    n = dim * S
    g = Image.new("RGBA", (n, n))
    c1, c2 = colori
    px_ = g.load()
    for y in range(n):
        for x in range(n):
            t = (x + y) / (2.0 * n)
            px_[x, y] = (int(c1[0] + (c2[0] - c1[0]) * t), int(c1[1] + (c2[1] - c1[1]) * t),
                         int(c1[2] + (c2[2] - c1[2]) * t), 255)
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, n - 1, n - 1], fill=255)
    g.putalpha(mask)
    g = g.resize((dim, dim), Image.Resampling.LANCZOS)
    ic = img_icona_imp(nome, int(dim * 0.56), (255, 255, 255))
    g.alpha_composite(ic, ((dim - ic.width) // 2, (dim - ic.height) // 2))
    return g


def img_banner_agg(w: int, h: int, c1, c2) -> Image.Image:
    """Copertina della pagina «Aggiornamento software»: sfumatura con grandi cerchi morbidi."""
    S = 2
    W, H = w * S, h * S
    base = sfumatura(W, H, [c1, c2], verticale=False).convert("RGBA")
    luce = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(luce)
    d.ellipse([W * 0.58, -H * 0.55, W * 1.18, H * 0.85], fill=(255, 255, 255, 46))
    d.ellipse([W * 0.74, H * 0.18, W * 1.12, H * 1.1], fill=(255, 255, 255, 34))
    d.ellipse([W * 0.42, H * 0.62, W * 0.7, H * 1.3], fill=(255, 255, 255, 26))
    luce = luce.filter(ImageFilter.GaussianBlur(H * 0.03))
    base.alpha_composite(luce)
    mask = _capa_rr(W, H, int(22 * S), fill=(255, 255, 255, 255)).getchannel("A")
    base.putalpha(mask)
    return base.resize((w, h), Image.Resampling.LANCZOS)


def icona_nav(nome: str, dim: int, colore) -> Image.Image:
    """Icone a tratto della barra laterale (home, sezioni, impostazioni), disegnate con Pillow."""
    S = 8
    n = dim * S
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = n / 24.0
    sp = max(2, int(round(1.9 * u)))
    col = tuple(colore[:3]) + (255,)

    def P(*pts):
        return [(x * u, y * u) for x, y in pts]

    if nome == "home":
        d.line(P((3, 11.5), (12, 3.5), (21, 11.5)), fill=col, width=sp, joint="curve")
        d.line(P((5.5, 10), (5.5, 20.5), (18.5, 20.5), (18.5, 10)), fill=col, width=sp, joint="curve")
        d.line(P((10, 20.5), (10, 14.5), (14, 14.5), (14, 20.5)), fill=col, width=sp, joint="curve")
    elif nome == "sezioni":
        d.line(P((3, 5.5), (9.5, 5.5), (11.5, 8.5), (21, 8.5), (21, 19.5), (3, 19.5), (3, 5.5)),
               fill=col, width=sp, joint="curve")
    elif nome == "guida":  # cerchio con il punto interrogativo
        d.ellipse([3 * u, 3 * u, 21 * u, 21 * u], outline=col, width=sp)
        d.line(P((9.4, 9.6), (10.2, 8), (11.9, 7.4), (13.6, 7.9), (14.4, 9.4), (13.8, 11), (12, 12.1), (12, 13.6)),
               fill=col, width=sp, joint="curve")
        d.ellipse([10.9 * u, 15.7 * u, 13.1 * u, 17.9 * u], fill=col)
    elif nome == "segnala":  # fumetto con il punto esclamativo
        d.line(P((4, 5), (20, 5), (20, 16), (10.5, 16), (6.5, 19.8), (6.5, 16), (4, 16), (4, 5)),
               fill=col, width=sp, joint="curve")
        d.line(P((12, 8.2), (12, 11.6)), fill=col, width=sp)
        d.ellipse([10.95 * u, 12.9 * u, 13.05 * u, 15 * u], fill=col)
    elif nome == "notifiche":  # campanella
        d.line(P((5, 17.5), (7, 15.5), (7, 11), (8.2, 7.8), (10.4, 6.2), (12, 5.8), (13.6, 6.2), (15.8, 7.8), (17, 11),
                 (17, 15.5), (19, 17.5), (5, 17.5)), fill=col, width=sp, joint="curve")
        d.line(P((12, 3.6), (12, 5.8)), fill=col, width=sp)
        d.line(P((10, 20.4), (14, 20.4)), fill=col, width=sp)
    elif nome == "menu":  # tre lineette
        for y_ in (7, 12, 17):
            d.line(P((4.5, y_), (19.5, y_)), fill=col, width=sp)
    elif nome == "x":  # croce: chiude il menu
        d.line(P((6.5, 6.5), (17.5, 17.5)), fill=col, width=sp)
        d.line(P((17.5, 6.5), (6.5, 17.5)), fill=col, width=sp)
    elif nome == "chiudi":  # freccia verso sinistra: chiude la barra
        d.line(P((14.5, 6), (8.5, 12), (14.5, 18)), fill=col, width=sp, joint="curve")
    elif nome == "apri":    # freccia verso destra: apre la barra
        d.line(P((9.5, 6), (15.5, 12), (9.5, 18)), fill=col, width=sp, joint="curve")
    else:  # impostazioni: ingranaggio
        cx = cy = 12 * u
        for k in range(8):
            a = k * math.pi / 4
            d.line([(cx + math.cos(a) * 7 * u, cy + math.sin(a) * 7 * u),
                    (cx + math.cos(a) * 10.4 * u, cy + math.sin(a) * 10.4 * u)], fill=col, width=int(3.6 * u))
        d.ellipse([cx - 7.4 * u, cy - 7.4 * u, cx + 7.4 * u, cy + 7.4 * u], fill=col)
        d.ellipse([cx - 3.6 * u, cy - 3.6 * u, cx + 3.6 * u, cy + 3.6 * u], fill=(0, 0, 0, 0))
    return im.resize((dim, dim), Image.Resampling.LANCZOS)


def icona_cartella_piena(w: int, h: int, colore) -> Image.Image:
    """Cartella piena e colorata (la scheda di una sezione)."""
    S = 6
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    scura = _mix(tuple(colore[:3]), (0, 0, 0), .22) + (255,)
    r = int(h * S * .16)
    d.rounded_rectangle([0, 0, int(w * S * .46), int(h * S * .52)], radius=r, fill=scura)
    d.rounded_rectangle([0, int(h * S * .16), w * S - 1, h * S - 1], radius=r, fill=tuple(colore[:3]) + (255,))
    luce = Image.new("RGBA", im.size, (255, 255, 255, 0))
    ImageDraw.Draw(luce).rounded_rectangle([0, int(h * S * .16), w * S - 1, int(h * S * .5)], radius=r,
                                           fill=(255, 255, 255, 38))
    luce.putalpha(ImageChops.multiply(luce.getchannel("A"), im.getchannel("A")))
    im.alpha_composite(luce)
    return im.resize((w, h), Image.Resampling.LANCZOS)


# --------------------------------------------------------------------------
# Interfaccia (tema scuro / chiaro: grigio-blu, accenti blu-viola-magenta come l'icona)
# --------------------------------------------------------------------------
TEMI = {
    "scuro": {
        "grad": ["#18212e", "#223044", "#2c3b52"],
        "bagliori": [("#7f42f7", 0.30, 1.0, 0.0, 1.1), ("#0e46fe", 0.55, 0.0, 1.08, 1.15)],
        "card": (255, 255, 255, 20), "card_bordo": (255, 255, 255, 38),
        "campo": "#1c2636", "campo_bordo": (255, 255, 255, 44), "card_campo": "#2a374c", "linea": "#3a4a62",
        "fg": "#f4f7fb", "mut": "#a9b8cf",
        "acc1": "#3d6fff", "acc2": "#c13af2", "acc_fg": "#ffffff",
        "vetro": (255, 255, 255, 28), "vetro_hover": (255, 255, 255, 56), "vetro_bordo": (255, 255, 255, 58),
        "rec": "#ff4d5a", "pausa": "#ffb020", "ok": "#8be9b0", "err": "#ffa08f",
    },
    "chiaro": {
        "grad": ["#f5f7fb", "#e6ebf6", "#d4daf2"],
        "bagliori": [("#ffffff", 0.65, 0.0, 0.0, 1.0), ("#7f42f7", 0.30, 1.0, 1.08, 1.15)],
        "card": (255, 255, 255, 150), "card_bordo": (255, 255, 255, 210),
        "campo": "#ffffff", "campo_bordo": (49, 65, 84, 70), "card_campo": "#eef1f8", "linea": "#cfd6e6",
        "fg": "#1b2740", "mut": "#5b6b88",
        "acc1": "#1f55ff", "acc2": "#b02fe0", "acc_fg": "#ffffff",
        "vetro": (49, 65, 84, 26), "vetro_hover": (49, 65, 84, 50), "vetro_bordo": (49, 65, 84, 60),
        "rec": "#e11d3f", "pausa": "#d97706", "ok": "#17724a", "err": "#b42318",
    },
}
FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI Semibold", 10)
FONT_T = ("Segoe UI Semibold", 15)
FONT_T2 = ("Segoe UI Semibold", 17)
FONT_H1 = ("Segoe UI Semibold", 26)
FONT_S = ("Segoe UI", 9)
FONT_SB = ("Segoe UI Semibold", 9)


class BarraTema:
    """Barra di scorrimento disegnata sul canvas, nei colori del tema (al posto di quella bianca di Windows).
    `muovi(f)` sposta il contenuto: f è la posizione dell'inizio della parte visibile (0-1).
    `imposta(lo, hi)` si collega a yscrollcommand di una lista, oppure si chiama a mano."""

    def __init__(self, app, x, y, h, muovi, spessore=6):
        c = app.c
        px = app._px
        self.cv, self.muovi = app.cv, muovi
        self.x, self.y0, self.h, self.sp = px(x), px(y), px(h), px(spessore)
        self.lo, self.hi = 0.0, 1.0
        self.col_traccia = _hex(_mix(_rgb(c["campo"]), _rgb(c["fg"]), .07))
        self.col_pomello = _hex(_mix(_rgb(c["campo"]), _rgb(c["fg"]), .40))
        self.col_attivo = c["acc2"]
        r = self.sp // 2
        self.r = r
        self.traccia = self.cv.create_line(self.x, self.y0 + r, self.x, self.y0 + self.h - r, width=self.sp,
                                           capstyle="round", fill=self.col_traccia, state="hidden")
        self.pomello = self.cv.create_line(self.x, self.y0 + r, self.x, self.y0 + r + 1, width=self.sp,
                                           capstyle="round", fill=self.col_pomello, state="hidden")
        self.visibile = False
        self.offset = 0
        app._barre.append(self)

    def _lunghezza(self) -> int:
        return max(self._min, int((self.hi - self.lo) * self.h)) if self.visibile else 0

    @property
    def _min(self) -> int:
        return self.sp * 3

    def _cima(self) -> int:
        """Posizione (in pixel) dell'inizio del pomello."""
        lung = self._lunghezza()
        spazio = 1.0 - (self.hi - self.lo)
        return self.y0 + int((self.lo / spazio) * (self.h - lung)) if spazio > 1e-9 else self.y0

    def imposta(self, lo, hi):
        self.lo, self.hi = float(lo), float(hi)
        self.visibile = (self.hi - self.lo) < 0.999
        stato = "normal" if self.visibile else "hidden"
        self.cv.itemconfig(self.traccia, state=stato)
        self.cv.itemconfig(self.pomello, state=stato)
        if self.visibile:
            lung = self._lunghezza()
            cima = self._cima()
            self.cv.coords(self.pomello, self.x, cima + self.r, self.x, max(cima + self.r + 1, cima + lung - self.r))

    def colpisce(self, x, y) -> bool:
        return self.visibile and abs(x - self.x) <= self.sp * 2 and self.y0 <= y <= self.y0 + self.h

    def premi(self, y):
        cima, lung = self._cima(), self._lunghezza()
        self.offset = y - cima if cima <= y <= cima + lung else lung // 2  # clic sulla traccia: il pomello salta lì
        self.cv.itemconfig(self.pomello, fill=self.col_attivo)
        self.trascina(y)

    def trascina(self, y):
        lung = self._lunghezza()
        corsa = self.h - lung
        spazio = 1.0 - (self.hi - self.lo)
        if corsa <= 0 or spazio <= 0:
            return
        frazione = max(0.0, min(1.0, (y - self.offset - self.y0) / corsa))
        try:
            self.muovi(frazione * spazio)
        except tk.TclError:
            pass   # la lista è già stata chiusa (cambio di schermata mentre si trascinava): niente da muovere

    def rilascia(self):
        self.cv.itemconfig(self.pomello, fill=self.col_pomello)


class App:
    """Tutto in una sola finestra: cambia solo il contenuto (nessun popup di Windows,
    a parte la scelta della cartella dei progetti). Durante la registrazione la finestra
    diventa una barretta senza cornice, piccola e trascinabile."""

    def __init__(self):
        global TEMA_HTML
        from PIL import ImageTk
        self._ImageTk = ImageTk
        self._prima_volta = not CONFIG_FILE.exists()  # nessuna config = presunta prima volta (va letto prima di salvare)
        self.cfg = carica_config()
        imposta_lingua(self.cfg.get("lingua") or lingua_sistema())
        self.tema = self.cfg.get("tema") if self.cfg.get("tema") in TEMI else "scuro"
        TEMA_HTML = self.tema
        imposta_barra(bool(self.cfg.get("barra_chiusa", False)))
        if not self.cfg.get("cartella_radice"):
            self.cfg["cartella_radice"] = str(Path.home() / "Documents" / "Registratore Azioni")
            salva_config(self.cfg)
        if self._prima_volta and (self.cfg.get("benvenuto_visto") or tutti_i_progetti(Path(self.cfg["cartella_radice"]))):
            self._prima_volta = False  # config persa ma progetti già presenti (o benvenuto già visto): non è la prima volta

        self.root = tk.Tk()
        self.root.withdraw()   # si mostra solo a schermata pronta: niente finestra che si allarga o si riempie a pezzi
        self.root.title(APP)
        _titolo0 = self.root.title
        self.root.title = lambda s_=None: _titolo0(tr(s_)) if s_ is not None else _titolo0()
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._chiudi)
        self.root.bind("<Configure>", self._su_configure)
        self.root.report_callback_exception = self._errore_tk
        self.root.bind("<F1>", self._guida)  # solo se la finestra ha il focus; ignorato durante la registrazione
        try:  # schermi HiDPI: i pixel del disegno seguono la scala di Windows
            self.k = max(1.0, float(self.root.winfo_fpixels("1i")) / 96.0)
        except Exception:
            self.k = 1.0
        self.cv = CanvasT(self.root, highlightthickness=0, bd=0, bg=self.c["grad"][0])  # mai bianco, nemmeno per un attimo
        self.cv.pack(fill="both", expand=True)
        self._vecchi_cv = []     # canvas delle schermate sostituite, da eliminare appena la nuova è a video
        self._barre = []         # barre di scorrimento della scena corrente
        self._barra_att = None   # quella che si sta trascinando
        self.cv.bind("<Button-1>", self._barre_premi, add="+")
        self.cv.bind("<B1-Motion>", self._barre_muovi, add="+")
        self.cv.bind("<ButtonRelease-1>", self._barre_rilascia, add="+")

        self.var_nome = tk.StringVar(master=self.root)
        self.var_fine = tk.StringVar(master=self.root)
        self.barra_nascosta = None
        self.rec = None
        # cosa registrare: "tutto", "solo" (solo i programmi scelti) o "tranne" (tutto fuori dai programmi scelti);
        # "app" = nomi degli exe in minuscolo. Non si salva: a ogni avvio si riparte da «Tutto lo schermo».
        self.filtro_app = {"modo": "tutto", "app": []}
        self.mostra_passi = False   # pannello «ultimi passi» aperto sulla barretta
        self.mostra_sens = False    # pannello della sensibilità (solo registrazione avanzata)
        self._sens_orig = 5
        self._firma_passi = None
        self.in_chiusura = False
        self.scena = ""
        self.base = None
        self._refs = []
        self._widgets = []
        self._senza_bordo = False
        self._righe_msg = 1
        self._imp_y = 0
        self._agg = None          # release stabile più nuova trovata (dict) oppure None
        self._agg_stato = ''      # testo per Impostazioni: controllo in corso, aggiornato, errore
        self._agg_ris = None      # risultato del controllo, consegnato dal thread
        self._agg_manuale = False
        self._agg_pop_pendente = False   # c'è una novità da mostrare nella finestrella
        self._pop_att = False
        self._pop_tok = 0
        self._notifiche = notifiche_carica()
        self._not_pulisci_agg()
        self._agg_da_notifiche()
        self.root.after(1500, self._not_poll)
        self.root.after(4000, self._agg_avvio)
        self._hover = False
        self._ico_stato = None
        self._tick = 0
        try:
            self.icon_img = ImageTk.PhotoImage(icona_pil(64))
            self.root.iconphoto(True, self.icon_img)
        except Exception:
            self.icon_img = None
        if self._prima_volta:
            self._scena_benvenuto()
        else:
            self._scena_avvio(pos="centro")
        self.root.after(1500, self._mostra_finestra)   # rete di sicurezza: la finestra non deve restare nascosta
        try:
            self.root.update_idletasks()
        except tk.TclError:
            pass
        self._mostra_finestra()

    def _mostra_finestra(self):
        try:
            if self.root.state() == "withdrawn":
                self.root.deiconify()
        except tk.TclError:
            pass

    @property
    def c(self):
        return TEMI[self.tema]

    # ---- barre di scorrimento nei colori del tema ----
    def _barre_premi(self, e):
        for b in self._barre:
            if b.colpisce(e.x, e.y):
                self._barra_att = b
                b.premi(e.y)
                return

    def _barre_muovi(self, e):
        b = self._barra_att
        if b and b.cv is self.cv:   # una barra di una schermata già sostituita non conta
            b.trascina(e.y)

    def _barre_rilascia(self, _e):
        if self._barra_att:
            self._barra_att.rilascia()
            self._barra_att = None

    def _lista(self, y, h, x=40, w=280):
        """Lista con la barra del tema a destra (dentro il riquadro che sta nello sfondo)."""
        c = self.c
        lb = tk.Listbox(self.cv, font=FONT, bg=c["campo"], fg=c["fg"], relief="flat", bd=0, highlightthickness=0,
                        selectbackground=c["acc2"], selectforeground="#ffffff", activestyle="none",
                        exportselection=False)
        self.cv.create_window(self._px(x), self._px(y), window=lb, anchor="nw", width=self._px(w), height=self._px(h))
        barra = BarraTema(self, x + w + 13, y + 6, h - 12, lb.yview_moveto)
        lb.config(yscrollcommand=barra.imposta)
        self._widgets.append(lb)
        return lb

    # ---- mattoncini di disegno (le misure sono "logiche": qui si moltiplicano per la scala) ----
    def _px(self, v) -> int:
        return int(round(v * self.k))

    def _modo_finestra(self, senza_bordo: bool):
        """Passa dalla finestra normale alla barretta senza cornice (e viceversa)."""
        if senza_bordo == self._senza_bordo:
            return
        r = self.root
        try:
            r.withdraw()
            r.overrideredirect(senza_bordo)
            r.update_idletasks()
            r.deiconify()
            if not senza_bordo:
                r.focus_force()
        except tk.TclError:
            pass
        self._senza_bordo = senza_bordo

    def _nuovo_canvas(self):
        cv = CanvasT(self.root, highlightthickness=0, bd=0)
        if getattr(self, "_slide_att", False) == "avanti":
            cv.place(x=max(2, self.root.winfo_width()), y=0, relwidth=1, relheight=1)   # entra da destra
        else:
            cv.place(x=0, y=0, relwidth=1, relheight=1)
        cv.bind("<Button-1>", self._barre_premi, add="+")
        cv.bind("<B1-Motion>", self._barre_muovi, add="+")
        cv.bind("<ButtonRelease-1>", self._barre_rilascia, add="+")
        return cv

    def _butta_vecchi(self):
        """Toglie i canvas delle schermate già sostituite (e i loro Entry/liste)."""
        if getattr(self, "_slide_att", False):   # la pagina sta scorrendo: il canvas vecchio serve ancora
            return
        vecchi, self._vecchi_cv = self._vecchi_cv, []
        self._refs_vecchi = []
        for cv, widgets in vecchi:
            for wd in widgets:
                try:
                    wd.destroy()
                except Exception:
                    pass
            try:
                cv.destroy()
            except Exception:
                pass

    def _h_base(self) -> int:
        """Altezza minima delle schermate larghe; su schermi bassi si riduce e il contenuto scorre."""
        return min(H_FISSA, max(440, int(self.root.winfo_screenheight() / self.k) - 130))

    def _h_vis(self) -> int:
        """Altezza delle schermate larghe: il minimo più quanto l'utente ha ingrandito la finestra."""
        return self._h_base() + getattr(self, "extra_h", 0)

    def _su_configure(self, e):
        """L'utente trascina il bordo o ingrandisce la finestra: dopo una breve pausa si ridisegna a quella misura."""
        if e.widget is not self.root or (self.scena not in SCENE_ANIMATE and self.scena != "benvenuto") or self._senza_bordo:
            return
        job = getattr(self, "_cfg_job", None)
        if job:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        self._cfg_job = self.root.after(90, self._ridimensiona)

    def _ridimensiona(self):
        global EXTRA_W
        self._cfg_job = None
        if (self.scena not in SCENE_ANIMATE and self.scena != "benvenuto") or self._senza_bordo:
            return
        w = round(self.root.winfo_width() / self.k)
        h = round(self.root.winfo_height() / self.k)
        if self.scena == "benvenuto":   # il benvenuto resta nella finestra: si rifà alla misura nuova
            if getattr(self, "_benv_uscendo", False) or (abs(w - self.w) <= 2 and abs(h - self.h) <= 2):
                return
            self._benv_senza_anim = True
            self._scena_benvenuto(w, h)
            return
        ew = max(0, w - (LARG_LATERALE + 570))
        eh = max(0, h - self._h_base())
        if abs(ew - EXTRA_W) <= 2 and abs(eh - getattr(self, "extra_h", 0)) <= 2:
            return  # è la misura che abbiamo già (o un arrotondamento)
        imposta_extra(ew)
        self.extra_h = eh
        self._ridisegna()

    def _scena(self, nome, w, h, pos=None, senza_bordo=False):
        """Svuota la finestra e prepara lo sfondo nuovo di w x h."""
        prima_scena = self.scena
        self.scena = nome
        if getattr(self, "_slide_pend", False):
            self._slide_pend = False
        else:
            self._slide_att = False   # un ridisegno o un'altra schermata a metà scorrimento: niente resta «in scorrimento»
        self._hover = False
        self._anim_tok = getattr(self, "_anim_tok", 0) + 1   # un'animazione in corso si ferma
        forza, self._anim_forza = getattr(self, "_anim_forza", False), False
        if (nome in SCENE_ANIMATE and not senza_bordo and self.cfg.get("animazioni", True)
                and (forza or (prima_scena and prima_scena != nome))):
            # In coda PRIMA che il canvas chieda di ridisegnarsi: così la dissolvenza parte prima che la schermata
            # nuova venga mai mostrata intera (altrimenti si vede un lampo e poi parte l'animazione).
            self.root.after_idle(lambda t=self._anim_tok: self._anim_entra(t))
        self._butta_vecchi()
        doppio = bool(nome in SCENE_ANIMATE and not senza_bordo and prima_scena in SCENE_ANIMATE
                      and not self._senza_bordo)
        if doppio:
            # Si disegna su un canvas nuovo, messo sopra quello vecchio: il vecchio resta visibile finché il nuovo
            # non è pronto, quindi non c'è mai un momento «vuoto» (era quello a lampeggiare).
            self._vecchi_cv.append((self.cv, list(self._widgets)))
            # le immagini del canvas vecchio devono restare vive finché si vede: se Python le libera, Tk le svuota
            # (sfondo e icone della barra laterale sparirebbero a metà scorrimento)
            self._refs_vecchi = getattr(self, "_refs_vecchi", []) + list(self._refs)
            self.cv = self._nuovo_canvas()
            self.root.after(120, self._butta_vecchi)
        else:
            for wd in self._widgets:
                try:
                    wd.destroy()
                except Exception:
                    pass
            self.cv.delete("all")
        self._widgets, self._refs = [], []
        self._barre, self._barra_att = [], None
        for ev in ("<Return>", "<Escape>"):
            self.root.unbind(ev)
        try:
            self.root.unbind_all("<MouseWheel>")
        except Exception:
            pass
        W, H = self._px(w), self._px(h)
        self.cv.config(width=W, height=H, bg=self.c["grad"][0], cursor="")
        self.base = img_sfondo(W, H, self.c)
        self.w, self.h = w, h
        self._rr_log = []
        self._modo_finestra(senza_bordo)
        benv = nome == "benvenuto" and not senza_bordo
        larga = (nome in SCENE_ANIMATE or benv) and not senza_bordo
        if benv:
            minimo = (self._px(BENV_MIN[0]), self._px(BENV_MIN[1]))
        else:
            minimo = (self._px(LARG_APERTA + 570), self._px(self._h_base()))
        chiave_wm = (larga, minimo[0], minimo[1], self.c["grad"][0])  # minimo fisso: aprire/chiudere la barra non tocca la finestra
        if chiave_wm != getattr(self, "_wm_prec", None):
            self._wm_prec = chiave_wm
            try:
                if larga:  # le schermate larghe si possono ingrandire (anche a tutto schermo); mai sotto il minimo
                    self.root.resizable(True, True)
                    self.root.minsize(chiave_wm[1], chiave_wm[2])
                else:
                    self.root.minsize(1, 1)
                    self.root.resizable(False, False)
                self.root.configure(bg=self.c["grad"][0])
            except tk.TclError:
                pass
        self._posiziona(W, H, pos)
        if bool(senza_bordo) != getattr(self, "_bordo_prec", None):
            self.root.update_idletasks()   # solo se cambia il tipo di finestra: ridisegnare a vuoto fa lampeggiare
            self._bordo_prec = bool(senza_bordo)
        hw = hwnd_finestra(self.root)
        if senza_bordo:
            self._titolo_prec = None
            if pos == "schermo":
                togli_arrotondamento(hw)
            else:
                arrotonda_finestra(hw, W, H, min(H, self._px(40)))
        else:
            chiave_t = (hw, self.tema, self.c["grad"][0])
            if chiave_t != getattr(self, "_titolo_prec", None):  # ogni volta ridisegnerebbe la barra del titolo
                self._titolo_prec = chiave_t
                togli_arrotondamento(hw)
                colora_titolo(hw, _rgb(self.c["grad"][0]), _rgb(self.c["fg"]), self.tema == "scuro")

    def _posiziona(self, W, H, pos):
        r = self.root
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        if pos == "schermo":      # benvenuto: copre tutto lo schermo
            W, H, x, y = sw, sh, 0, 0
        elif pos == "alto_dx":
            x, y = sw - W - self._px(24), self._px(10)
        elif pos == "centro":
            x, y = (sw - W) // 2, max(10, (sh - H) // 3)
        elif pos == "rec_resta":  # la barra cambia larghezza: il bordo destro resta dov'è
            m = re.match(r"(\d+)x\d+([+-]\d+)([+-]\d+)", r.geometry())
            if m:
                x, y = int(m.group(2)) + int(m.group(1)) - W, int(m.group(3))
            else:
                x, y = sw - W - self._px(24), self._px(10)
            x, y = max(0, min(x, sw - W)), max(0, min(y, sh - H))
        else:  # resta dov'e'
            try:
                if r.state() == "zoomed":
                    return  # finestra a tutto schermo: la misura la decide Windows
            except tk.TclError:
                pass
            m = re.match(r"\d+x\d+([+-]\d+)([+-]\d+)", r.geometry())
            x, y = (int(m.group(1)), int(m.group(2))) if m else (100, 100)
            x, y = max(0, min(x, sw - W)), max(0, min(y, sh - H))
        nuova = f"{W}x{H}+{x}+{y}"
        if r.geometry() != nuova:   # stessa misura e posizione: non si tocca la finestra (Windows la ridisegnerebbe)
            r.geometry(nuova)

    def _rr(self, x0, y0, x1, y1, r, fill=None, outline=None):
        box = (self._px(x0), self._px(y0), self._px(x1), self._px(y1))
        self._rr_log.append((box, self._px(r), fill, outline))   # serve se poi la schermata scorre
        rr_su(self.base, box, self._px(r), fill, outline, 1)

    def _campo_bg(self, x, y, w, h):
        c = self.c
        self._rr(x, y, x + w, y + h, 12, _rgb(c["campo"]) + (255,), c["campo_bordo"])

    def _sfondo_pronto(self, tag=None):
        foto = self._ImageTk.PhotoImage(self.base)
        self._refs.append(foto)
        self.cv.create_image(0, 0, image=foto, anchor="nw", tags=(tag,) if tag else ())

    def _testo(self, x, y, s, font=FONT, fill=None, anchor="nw", width=None, justify="left"):
        return self.cv.create_text(self._px(x), self._px(y), text=s, font=font, fill=fill or self.c["fg"],
                                   anchor=anchor, width=self._px(width) if width else 0, justify=justify)

    def _etichetta(self, x, y, s):
        return self._testo(x, y, s, FONT_S, self.c["mut"])

    def _righe_testo(self, testo, larg, font=FONT_S) -> int:
        """Quante righe occupa un testo che va a capo entro larg pixel logici (serve a dimensionare la finestra)."""
        f = tkfont.Font(font=font)
        massimo = max(1, self._px(larg))
        n = 0
        for par in tr(str(testo)).split("\n"):
            n += 1
            riga = ""
            for parola in par.split(" "):
                prova = f"{riga} {parola}".strip()
                if riga and f.measure(prova) > massimo:
                    n += 1
                    riga = parola
                else:
                    riga = prova
                lunga = f.measure(riga)
                if lunga > massimo:  # parola senza spazi (es. un percorso): Tk la spezza da sola
                    n += lunga // massimo
                    riga = ""
        return n

    def _ellissi(self, testo, larg, font=FONT_S) -> str:
        """Accorcia un testo lungo (es. un percorso) con «…» in mezzo, così sta in larg pixel logici."""
        f = tkfont.Font(font=font)
        massimo = self._px(larg)
        t = tr(str(testo))
        if f.measure(t) <= massimo:
            return t
        testa = t[:3]
        for k in range(len(t) - 3, 0, -1):
            prova = testa + "…" + t[-k:]
            if f.measure(prova) <= massimo:
                return prova
        return testa + "…"

    @staticmethod
    def _corto(testo, massimo=150) -> str:
        t = str(testo)
        return t if len(t) <= massimo else t[:massimo - 1].rstrip() + "…"

    def _aiuto(self, x, y, ancora):
        """Piccolo «?» rotondo (x, y = centro): apre la guida nel punto che spiega questa schermata."""
        c = self.c
        D_ = self._px(18)
        n = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro"], c["vetro_bordo"]))
        o = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro_hover"], c["vetro_bordo"]))
        it = self.cv.create_image(self._px(x), self._px(y), image=n, anchor="center")
        tx = self.cv.create_text(self._px(x), self._px(y), text="?", font=FONT_SB, fill=c["mut"])
        self._mani((it, tx),
                   entra=lambda _e: (self.cv.itemconfig(it, image=o), self.cv.itemconfig(tx, fill=c["fg"]),
                                     self.cv.config(cursor="hand2")),
                   esce=lambda _e: (self.cv.itemconfig(it, image=n), self.cv.itemconfig(tx, fill=c["mut"]),
                                    self.cv.config(cursor="")),
                   click=lambda _e: self._guida(ancora=ancora))

    def _entry(self, x, y, w, h, var):
        c = self.c
        e = tk.Entry(self.cv, textvariable=var, font=FONT, bg=c["campo"], fg=c["fg"],
                     insertbackground=c["fg"], relief="flat", bd=0, highlightthickness=0)
        self.cv.create_window(self._px(x + 14), self._px(y + h / 2), window=e, anchor="w",
                              width=self._px(w - 28), height=self._px(h - 14))
        self._widgets.append(e)
        return e

    def _foto(self, img):
        foto = self._ImageTk.PhotoImage(img)
        self._refs.append(foto)
        return foto

    def _mani(self, oggetti, entra=None, esce=None, click=None):
        cv0 = self.cv

        def solo_qui(f):
            # Mentre si cambia schermata il canvas vecchio resta sotto per un attimo: i suoi eventi (es. «esce»)
            # non devono toccare gli elementi del canvas nuovo, che hanno gli stessi numeri (l'icona spariva).
            def g(e):
                if self.cv is cv0:
                    return f(e)
            return g
        for o in oggetti:
            if entra:
                cv0.tag_bind(o, "<Enter>", solo_qui(entra))
            if esce:
                cv0.tag_bind(o, "<Leave>", solo_qui(esce))
            if click:
                cv0.tag_bind(o, "<Button-1>", solo_qui(click))

    def _bottone(self, x, y, w, h, testo, cmd, primario=False, font=FONT_B):
        c = self.c
        W, H, R = self._px(w), self._px(h), self._px(h / 2)
        if primario:
            n = img_bottone(W, H, R, _rgb(c["acc1"]), _rgb(c["acc2"]))
            o = img_bottone(W, H, R, _mix(_rgb(c["acc1"]), (255, 255, 255), .18),
                            _mix(_rgb(c["acc2"]), (255, 255, 255), .18))
            col = c["acc_fg"]
        else:
            n = _capa_rr(W, H, R, c["vetro"], c["vetro_bordo"])
            o = _capa_rr(W, H, R, c["vetro_hover"], c["vetro_bordo"])
            col = c["fg"]
        pn, po = self._foto(n), self._foto(o)
        it = self.cv.create_image(self._px(x), self._px(y), image=pn, anchor="nw")
        tx = self.cv.create_text(self._px(x + w / 2), self._px(y + h / 2), text=testo, font=font, fill=col)
        self._mani((it, tx),
                   entra=lambda _e: (self.cv.itemconfig(it, image=po), self.cv.config(cursor="hand2")),
                   esce=lambda _e: (self.cv.itemconfig(it, image=pn), self.cv.config(cursor="")),
                   click=lambda _e: cmd())
        return it, tx

    def _link(self, x, y, s, cmd, anchor="nw", font=FONT_S):
        c = self.c
        t = self._testo(x, y, s, font, c["mut"], anchor)
        self._mani((t,),
                   entra=lambda _e: (self.cv.itemconfig(t, fill=c["fg"]), self.cv.config(cursor="hand2")),
                   esce=lambda _e: (self.cv.itemconfig(t, fill=c["mut"]), self.cv.config(cursor="")),
                   click=lambda _e: cmd())
        return t

    def _pillole(self, x, y, opzioni, selezionata, cmd, w=72, h=30, gap=8):
        """Scelta a pulsanti (al posto del menu a tendina). Restituisce la funzione che cambia la selezione."""
        c = self.c
        W, H, R = self._px(w), self._px(h), self._px(h / 2)
        on = self._foto(img_bottone(W, H, R, _rgb(c["acc1"]), _rgb(c["acc2"])))
        off = self._foto(_capa_rr(W, H, R, c["vetro"], c["vetro_bordo"]))
        voci = {}
        for i, nome in enumerate(opzioni):
            px_ = x + i * (w + gap)
            it = self.cv.create_image(self._px(px_), self._px(y), image=off, anchor="nw")
            tx = self.cv.create_text(self._px(px_ + w / 2), self._px(y + h / 2), text=nome, font=FONT)
            voci[nome] = (it, tx)
            self._mani((it, tx), click=lambda _e, n=nome: cmd(n),
                       entra=lambda _e: self.cv.config(cursor="hand2"), esce=lambda _e: self.cv.config(cursor=""))

        def seleziona(sel):
            for nome, (it, tx) in voci.items():
                attiva = nome == sel
                self.cv.itemconfig(it, image=on if attiva else off)
                self.cv.itemconfig(tx, fill=c["acc_fg"] if attiva else c["fg"],
                                   font=FONT_B if attiva else FONT)
        seleziona(selezionata)
        return seleziona

    def _intestazione(self, titolo, sotto=None, x=34):
        """Logo arrotondato + titolo, in alto."""
        logo = self._foto(icona_pil(self._px(40)))
        self.cv.create_image(self._px(x), self._px(26), image=logo, anchor="nw")
        self._testo(x + 50, 37 if sotto else 46, titolo, FONT_T, anchor="w")
        if sotto:
            self._testo(x + 50, 58, sotto, FONT_S, self.c["mut"], anchor="w")

    def _msg(self, testo, ok=True):
        """Messaggio nella finestra (al posto dei popup)."""
        testo = self._corto(testo)
        if self.scena == "avvio":
            servono = max(1, self._righe_testo(testo, CW))
            if servono > self._righe_msg:  # il messaggio non ci sta: ricostruisco la schermata piu' alta
                self._scena_avvio(msg=testo, ok=ok)
                return
        if getattr(self, "t_msg", None) and self.scena in ("avvio", "progetti", "backup", "sezioni", "scegli",
                                                           "sezione_nome", "notifiche"):
            self.cv.itemconfig(self.t_msg, text=testo, fill=self.c["ok"] if ok else self.c["err"])

    # ---- barra laterale (Home · Sezioni · Impostazioni) ----
    def _radice(self) -> Path:
        return Path(self.cfg.get("cartella_radice", ""))

    def _sezione_corrente(self) -> str:
        """Sezione scelta nella Home; vuoto se non ce n'è una o se la cartella non esiste più."""
        nome = str(self.cfg.get("sezione_corrente") or "")
        if nome and nome_sezione_valido(nome)[0] == nome and (self._radice() / nome).is_dir():
            return nome
        return ""

    def _pannello_laterale(self):
        """Sfondo della barra laterale (da chiamare prima di _sfondo_pronto)."""
        self._rr(0, 0, LARG_LATERALE, self.h, 0, self.c["card"])

    def _navigazione(self, attiva):
        """Le tre voci (Home, Sezioni, Impostazioni) e in basso Guida e Segnala. La barra si può chiudere (restano
        le icone). Resta ferma anche quando il contenuto scorre."""
        c = self.c
        px = self._px
        prima = len(self.cv.find_all())
        L = LARG_LATERALE
        chiusa = bool(self.cfg.get("barra_chiusa", False))
        self.cv.create_line(px(L), 0, px(L), px(self.h), fill=c["linea"])

        def voce(y, chiave, testo, cmd, on=False, h=40, font=FONT, pieno=False, destra=False):
            """Una riga della barra: icona (e nome, se la barra è aperta) con il passaggio del mouse."""
            W_, H_ = px(L - 24), px(h)
            vuoto = self._foto(_capa_rr(W_, H_, px(h / 2 if pieno else 12), *((c["vetro"], c["vetro_bordo"]) if pieno else ())))
            passa = self._foto(_capa_rr(W_, H_, px(h / 2 if pieno else 12), c["vetro_hover"] if pieno else c["vetro"],
                                        c["vetro_bordo"] if pieno else None))
            attivo = self._foto(_capa_rr(W_, H_, px(12), c["vetro_hover"], c["vetro_bordo"]))
            it = self.cv.create_image(px(12), px(y), image=attivo if on else vuoto, anchor="nw")
            ic_n = self._foto(icona_nav(chiave, px(20), _rgb(c["fg"] if on else c["mut"])))
            ic_h = self._foto(icona_nav(chiave, px(20), _rgb(c["fg"])))
            ic = self.cv.create_image(px(L / 2 if chiusa else 31), px(y + h / 2), image=ic_n, anchor="center")
            parti = [it, ic]
            tx = None
            if not chiusa:
                if destra:  # il testo tutto a destra
                    tx = self._testo(L - 12 - 20, y + h / 2, testo, font, c["fg"], anchor="e")
                else:
                    tx = self._testo(54, y + h / 2, testo, FONT_B if on else font, c["fg"] if on else c["mut"], anchor="w")
                parti.append(tx)
            if on:
                self.cv.create_image(px(12), px(y + h / 2 - 9), image=self._foto(
                    img_bottone(px(4), px(18), px(2), _rgb(c["acc1"]), _rgb(c["acc2"]))), anchor="nw")
                return

            def entra(_e):
                self.cv.itemconfig(it, image=passa)
                self.cv.itemconfig(ic, image=ic_h)
                if tx:
                    self.cv.itemconfig(tx, fill=c["fg"])
                self.cv.config(cursor="hand2")

            def esce(_e):
                self.cv.itemconfig(it, image=vuoto)
                self.cv.itemconfig(ic, image=ic_n)
                if tx:
                    self.cv.itemconfig(tx, fill=c["mut"])
                self.cv.config(cursor="")

            self._mani(tuple(parti), entra=entra, esce=esce, click=lambda _e, f=cmd: f())

        # in alto: pulsante con gli angoli smussati. Aperto: «Chiudi menu»; chiuso: solo l'icona (apre il menu)
        voce(16, "menu" if chiusa else "x", "Chiudi", self._barra_alterna, h=42, font=FONT_B, pieno=True, destra=True)

        voci = (("home", "Home", self._scena_avvio), ("sezioni", "Sezioni", self._scena_sezioni),
                ("impostazioni", "Impostazioni", lambda: self._scena_impostazioni("hub")))
        for i, (chiave, testo, cmd) in enumerate(voci):
            voce(72 + i * 48, chiave, testo, cmd, on=chiave == attiva)

        # in basso: Guida e Segnala, con la stessa grafica delle voci sopra
        self.cv.create_line(px(18), px(self.h - 186), px(L - 18), px(self.h - 186), fill=c["linea"])
        voce(self.h - 174, "notifiche", "Notifiche", self._scena_notifiche, on=attiva == "notifiche", h=38, font=FONT_S)
        voce(self.h - 132, "guida", "Guida", self._guida, h=38, font=FONT_S)
        voce(self.h - 90, "segnala", "Segnala", self._segnala, h=38, font=FONT_S)

        if not chiusa:
            self._testo(26, self.h - 30, f"v{VERSION}", FONT_S, c["mut"])
        for i in self.cv.find_all()[prima:]:
            self.cv.addtag_withtag("fisso", i)
        self._badge()

    def _badge(self):
        """Il numerino rosso sulla campanella: quante notifiche ci sono. Si aggiorna senza ridisegnare la schermata."""
        try:
            self.cv.delete("badge")
        except tk.TclError:
            return
        n = len(self._notifiche)
        if not n or self.scena not in SCENE_ANIMATE:
            return
        c, px = self.c, self._px
        chiusa = bool(self.cfg.get("barra_chiusa", False))
        x = (LARG_LATERALE / 2 + 9) if chiusa else 40
        y = self.h - 174 + 6
        D_ = px(16)
        pall = self._foto(_capa_rr(D_, D_, D_ // 2, _rgb(c["rec"]) + (255,)))
        a = self.cv.create_image(px(x), px(y), image=pall, anchor="center", tags=("badge", "fisso"))
        b = self.cv.create_text(px(x), px(y), text=str(n) if n < 10 else "9+", font=("Segoe UI Semibold", 7),
                                fill="#ffffff", tags=("badge", "fisso"))
        for i in (a, b):
            self.cv.tag_bind(i, "<Button-1>", lambda _e: self._scena_notifiche())

    def _barra_alterna(self):
        """Chiude o apre la barra laterale e ridisegna la schermata (con l'animazione)."""
        if self.rec is not None or self.scena == "rec":
            return
        chiusa = not bool(self.cfg.get("barra_chiusa", False))
        self.cfg["barra_chiusa"] = chiusa
        salva_config(self.cfg)
        self._anim_forza = False  # niente dissolvenza del contenuto: cambia solo la barra, il resto non deve sfarfallare
        def cambia():
            vecchia = LARG_LATERALE
            imposta_barra(chiusa)
            imposta_extra(EXTRA_W + vecchia - LARG_LATERALE)  # la finestra non cambia misura: cambia lo spazio vuoto
        self._ridisegna(prima=cambia)

    def _ridisegna(self, prima=None):
        """Rifà la schermata larga che si sta guardando (stesso contenuto, nuova misura), senza perdere la scelta fatta."""
        s_ = self.scena
        sel = 0
        testo_nome = None
        try:
            if s_ == "progetti":
                cur = self.lb.curselection()
                sel = int(cur[0]) if cur else 0
            elif s_ == "backup":
                sel = int(self.lb_bk.curselection()[0])
            elif s_ == "sezione_nome":
                testo_nome = self.var_sez.get()
            elif s_ == "app":
                self._app_tmp = self._leggi_filtro_tmp()
        except Exception:
            pass
        if prima:
            prima()
        if s_ == "sezioni":
            self._scena_sezioni(sposta=getattr(self, "_sposta_att", None))
        elif s_ == "notifiche":
            self._scena_notifiche()
        elif s_ == "impostazioni":
            self._scena_impostazioni()
        elif s_ == "progetti":
            self._scena_sezione(self.sez_att, sel=sel)
        elif s_ == "scegli":
            self._scena_scegli_sezione(self._sc_modo, self._sc_prog)
        elif s_ == "app":
            self._scena_app(getattr(self, "_app_tmp", None) or self._leggi_filtro_tmp())
        elif s_ == "backup":
            self._scena_backup(sel=sel)
        elif s_ == "compressione":
            self._scena_compressione()
        elif s_ == "sezione_nome":
            self._scena_nome_sezione(self._nome_annulla, self._nome_dopo, self._nome_esist)
            if testo_nome is not None:
                self.var_sez.set(testo_nome)
        else:
            self._scena_avvio()

    # ---- animazione di entrata delle schermate: dissolvenza + piccolo scorrimento verso l'alto ----
    def _anim_entra(self, token):
        if token != self._anim_tok or self.scena not in SCENE_ANIMATE:
            return
        cv = self.cv
        try:
            ids = [i for i in cv.find_all()[1:] if "fisso" not in cv.gettags(i)]
            if not ids:
                return
            finestre = [i for i in ids if cv.type(i) == "window"]  # Entry e liste: non si possono sfumare
            for i in finestre:
                cv.itemconfigure(i, state="hidden")
            try:
                fuoco = self.root.focus_get()
            except Exception:
                fuoco = None
            for i in ids:
                cv.addtag_withtag("animmove", i)
            L = self._px(LARG_LATERALE) + 1
            W, H = self._px(self.w), self._px(self.h)
            fondo = img_sfondo(W, H, self.c).crop((L, 0, W, H)).convert("RGBA")
            dy = self._px(ANIM_SCARTO)
            cv.move("animmove", 0, dy)
            ov = cv.create_image(L, 0, anchor="nw", tags=("anim",))
            self._anim_refs = []
            stato = {"off": dy, "t0": time.time()}
        except Exception:
            _log.exception("Animazione non avviata")
            self._anim_fine(finestre=[], fuoco=None)
            return

        def passo():
            if token != self._anim_tok:
                return
            try:
                t = min(1.0, (time.time() - stato["t0"]) / ANIM_SEC)
                e = 1 - (1 - t) ** 3  # parte veloce, finisce piano
                off = int(round(dy * (1 - e)))
                if off != stato["off"]:
                    cv.move("animmove", 0, off - stato["off"])
                    stato["off"] = off
                if t >= 1.0:
                    self._anim_fine(finestre, fuoco)
                    return
                im = fondo.copy()
                im.putalpha(int(255 * (1 - e)))
                foto = self._ImageTk.PhotoImage(im)
                self._anim_refs.append(foto)
                cv.itemconfigure(ov, image=foto)
                self._anim_refs = self._anim_refs[-2:]
                self.root.after(12, passo)
            except Exception:
                _log.exception("Errore nell'animazione")
                self._anim_fine(finestre, fuoco, stato["off"])

        passo()

    def _anim_fine(self, finestre, fuoco, off=0):
        cv = self.cv
        try:
            if off:
                cv.move("animmove", 0, -off)
            cv.delete("anim")
            for i in finestre:
                cv.itemconfigure(i, state="normal")
            cv.dtag("animmove")
            self._anim_refs = []
            if fuoco is not None:
                fuoco.focus_set()
        except Exception:
            pass

    # ---- schermata iniziale ----
    def _scena_avvio(self, pos=None, msg=None, ok=True):
        c = self.c
        msg = self._corto(msg) if msg else msg
        righe = max(1, self._righe_testo(msg, CW)) if msg else 1
        self._righe_msg = righe
        vm_on = bool(self.cfg.get("modalita_vm", False))  # attivata in Impostazioni: compare «Avvia registrazione avanzata»
        sezioni = elenca_sezioni(self._radice())          # se non ce n'è nessuna, il campo «Sezione» non si vede
        dv = 90 if sezioni else 0     # seconda riga (Sezione) solo se ci sono sezioni
        dm = 52 if vm_on else 0       # spazio per il tasto «Avvia registrazione avanzata»
        y_msg = 356 + dv + dm
        self._pop_att = False   # la finestrella degli aggiornamenti, se c'era, sparisce con la schermata
        tot = max(440, y_msg + 14 * righe + 50)
        vis = self._h_vis()
        self._scena("avvio", LARG_PAG, vis, pos)
        self.root.title(APP)
        self.root.attributes("-topmost", False)
        nascondi_da_cattura(hwnd_finestra(self.root), False)  # la finestra normale puo' essere catturata

        self._pannello_laterale()
        self._campo_bg(CX, 120, CW, 42)
        self._sfondo_pronto()
        self._navigazione("home")

        self._intestazione("Registratore azioni", "Un passo, uno screenshot", x=CX)
        self._etichetta(CX, 100, "Nome del progetto")
        e = self._entry(CX, 120, CW, 42, self.var_nome)
        e.focus_set()

        # prima riga: qualità a sinistra, cosa registrare a destra
        self._etichetta(CX, 182, "Qualità")
        self._aiuto(CX + 262, 189, "qualita")
        corrente = self.cfg["modalita_corrente"]
        attive = modalita_attive(self.cfg)
        self.var_modo = corrente if corrente in attive else ("MozJPEG" if "MozJPEG" in attive else "Normale")
        poche = len(attive) <= 3
        self._sel_pill = self._pillole(CX, 204, list(attive), self.var_modo, self._sel_modo,
                                       w=96 if poche else 62, gap=8 if poche else 4)
        self._sel_modo(self.var_modo, salva=False)

        larg_b = CW - COL_B
        self._etichetta(CX + COL_B, 182, "Cosa registrare")
        self._aiuto(CX + CW - 9, 189, "programma")
        testo_app = descrizione_filtro(self.filtro_app["modo"], self.filtro_app["app"]) or "Tutto lo schermo"
        self._bottone(CX + COL_B, 204, larg_b, 36, self._ellissi(testo_app, larg_b - 48, FONT) + "   ›",
                      self._scena_app, font=FONT)

        # seconda riga (solo se ci sono sezioni)
        if sezioni:
            self._etichetta(CX, 258, "Sezione")
            self._aiuto(CX + CW - 9, 265, "sezioni")
            nome_s = self._sezione_corrente() or "Nessuna"
            self._bottone(CX, 280, CW, 36, self._ellissi(nome_s, CW - 60, FONT) + "   ›",
                          lambda: self._scena_scegli_sezione("home"), font=FONT)

        self._bottone(CX, 252 + dv, CW, 50, "Avvia registrazione", self._avvia, primario=True)
        if vm_on:
            # compare solo se le macchine virtuali sono attivate in Impostazioni
            self._bottone(CX, 310 + dv, CW, 42, "Avvia registrazione avanzata", lambda: self._avvia(vm=True), font=FONT)
            self._aiuto(CX + CW - 27, 310 + dv + 21, "macchine-virtuali")
        pausa = str(self.cfg.get("tasto_pausa", "f10")).upper()
        fine = str(self.cfg.get("tasto_fine", "f9")).upper()
        self._testo(CX + CW / 2, 316 + dv + dm, f"{pausa} pausa   ·   {fine} fine", FONT_S, c["mut"], anchor="n")
        if not self.cfg.get("registra_testo_digitato", True):
            # promemoria: finche' e' spento, nei passi ci sono solo pallini. Un clic porta alle Impostazioni.
            avv = self._testo(CX + CW / 2, 334 + dv + dm, "Testo digitato spento: nei passi solo pallini", FONT_S, c["err"],
                              anchor="n")
            self._mani((avv,), click=lambda _e: self._scena_impostazioni(),
                       entra=lambda _e: self.cv.config(cursor="hand2"), esce=lambda _e: self.cv.config(cursor=""))

        self.t_msg = self._testo(CX, y_msg, "", FONT_S, c["ok"], width=CW)
        if msg:
            self._msg(msg, ok)
        if self._agg and self._agg_pop_pendente and self.cfg.get("aggiornamenti", True):
            self.root.after(450, self._agg_popup)   # dopo l'animazione di entrata della schermata
        self.root.bind("<Return>", lambda _e: self._avvia())
        self._scorri_scena(tot, vis)

    def _sel_modo(self, nome, salva=True):
        self.var_modo = nome
        self._sel_pill(nome)
        if salva:
            self.cfg["modalita_corrente"] = nome
            salva_config(self.cfg)

    # ---- benvenuto: compare solo alla presunta prima volta, a tutto schermo, con dissolvenza in entrata e in uscita ----
    def _bottone_benv(self, x, y, w, h, testo, icona, cmd, primario=False):
        """Pulsante del benvenuto: icona + testo centrati; il principale e' pieno (blu -> viola) con un alone."""
        px = self._px
        W, H, R = px(w), px(h), px(h / 2)
        pad = px(16) if primario else 0
        if primario:
            c1, c2 = (45, 105, 255), (178, 66, 252)
            def fai(c1, c2, a):
                im = Image.new("RGBA", (W + 2 * pad, H + 2 * pad), (0, 0, 0, 0))
                ombra = Image.new("RGBA", im.size, (0, 0, 0, 0))
                ImageDraw.Draw(ombra).rounded_rectangle([pad, pad + px(6), pad + W, pad + px(6) + H], radius=R, fill=c1 + (a,))
                im.alpha_composite(ombra.filter(ImageFilter.GaussianBlur(pad * 0.55)))
                im.alpha_composite(img_bottone(W, H, R, c1, c2), (pad, pad))
                return im
            n, o = fai(c1, c2, 120), fai(_mix(c1, (255, 255, 255), .16), _mix(c2, (255, 255, 255), .16), 170)
        else:
            n = _capa_rr(W, H, R, (255, 255, 255, 13), (140, 150, 255, 62))
            o = _capa_rr(W, H, R, (255, 255, 255, 30), (160, 170, 255, 110))
        pn, po = self._foto(n), self._foto(o)
        it = self.cv.create_image(px(x) - pad, px(y) - pad, image=pn, anchor="nw")
        fnt = ("Segoe UI Semibold" if primario else "Segoe UI", int(max(12, min(20, h * 0.26))))
        try:
            tw = tkfont.Font(font=fnt).measure(testo)
        except Exception:
            tw = int(len(testo) * fnt[1] * 1.0)
        D_ = px(h * (0.40 if primario else 0.36))
        gap = px(16)
        x0 = px(x + w / 2) - (D_ + gap + tw) // 2
        ic = self.cv.create_image(x0 + D_ // 2, px(y + h / 2), anchor="center", image=self._foto(img_icona_benv(icona, D_)))
        tx = self.cv.create_text(x0 + D_ + gap + tw // 2, px(y + h / 2), text=testo, font=fnt, fill="#FFFFFF", anchor="center")
        self._mani((it, ic, tx),
                   entra=lambda _e: (self.cv.itemconfig(it, image=po), self.cv.config(cursor="hand2")),
                   esce=lambda _e: (self.cv.itemconfig(it, image=pn), self.cv.config(cursor="")),
                   click=lambda _e: cmd())

    def _scena_benvenuto(self, w=None, h=None):
        """Il benvenuto è una finestra normale (con la sua barra del titolo): si può spostare, ingrandire e chiudere.
        Le animazioni restano dentro la finestra, anche se la si allarga."""
        prima = self.scena != "benvenuto"
        if w is None or h is None:
            w, h = BENV_W, BENV_H
        w, h = max(BENV_MIN[0], int(w)), max(BENV_MIN[1], int(h))
        self._benv_uscendo = False
        self._scena("benvenuto", w, h, "centro" if prima else None)
        self.root.title(APP)
        try:
            hw = hwnd_finestra(self.root)
            colora_titolo(hw, (7, 11, 40), (244, 246, 255), True)   # barra del titolo dello stesso blu notte
            self._titolo_prec = None                                  # la schermata dopo la rimette del suo colore
            self.root.configure(bg="#070B28")
        except Exception:
            pass
        try:
            self.base = img_sfondo_benvenuto(self._px(w), self._px(h))
            self.cv.config(bg="#070B28")
        except Exception:
            _log.exception("Sfondo del benvenuto non disegnato")
        self._sfondo_pronto()
        cv, px = self.cv, self._px
        mx, div = w * 0.08, w * 0.56
        colw = div - mx - 30
        bx = w * 0.60
        bw = max(230.0, min(540.0, w - bx - w * 0.06))
        fam = "Segoe UI Semibold"
        pt = int(max(24, min(54, h * 0.055)))

        def larg_titolo(p):
            try:
                return tkfont.Font(font=(fam, p)).measure("Registratore Azioni")
            except Exception:
                return int(p * 1.35 * 0.56 * 19)
        while pt > 20 and larg_titolo(pt) > px(colw):
            pt -= 2
        try:
            lh = tkfont.Font(font=(fam, pt)).metrics("linespace") / self.k
        except Exception:
            lh = pt * 1.8
        L = int(max(64, min(132, h * 0.14)))
        gap1, gap2 = h * 0.045, h * 0.032
        pts = int(max(13, min(22, h * 0.026)))
        lh *= 0.80                                # righe del titolo ravvicinate
        tot = L + gap1 + 2 * lh + gap2 + pts * 1.9
        y0 = max(20.0, (h - tot) / 2 - h * 0.02)
        ytit = y0 + L + gap1
        ysub = ytit + 2 * lh + gap2
        bande = []

        def gruppo(nome, rett, disegna):
            n0 = cv.find_all()[-1] if cv.find_all() else 0
            disegna()
            for i in cv.find_all():
                if i > n0:
                    cv.addtag_withtag(nome, i)
            bande.append((nome, rett))

        def logo():
            pad = int(px(L) * 0.4)
            cv.create_image(px(mx) - pad, px(y0) - pad, anchor="nw", image=self._foto(img_logo_benvenuto(px(L))))
        gruppo("b0", (mx - 40, y0 - 40, mx + L + 40, y0 + L + 40), logo)

        def titolo():
            self._testo(mx, ytit, "Benvenuto in", (fam, pt), "#F4F6FF")
            larg = larg_titolo(pt)
            im = img_testo_sfumato("Registratore Azioni", larg, (56, 120, 255), (176, 84, 250))
            if im is not None:
                cv.create_image(px(mx), px(ytit + lh) - 2, anchor="nw", image=self._foto(im))
            else:
                self._testo(mx, ytit + lh, "Registratore Azioni", (fam, pt), "#7C8CFF")
        gruppo("b1", (mx - 10, ytit - 6, mx + colw, ytit + 2 * lh + 10), titolo)

        gruppo("b2", (mx - 10, ysub - 6, mx + colw, ysub + pts * 2.2),
               lambda: self._testo(mx, ysub, "Un passo, uno screenshot.", ("Segoe UI", pts), "#7C86C8"))

        hp, hs = max(50.0, min(96.0, h * 0.105)), max(44.0, min(84.0, h * 0.09))
        gp = h * 0.026
        ttot = hp + 2 * hs + 2 * gp
        hl = max(38.0, min(48.0, h * 0.045))          # selettore della lingua, sotto ai pulsanti
        yl = ttot + h * 0.04                          # linea sottile
        yb = (h - (yl + 22 + hl)) / 2
        cv.create_line(px(div), px(yb - h * 0.05), px(div), px(yb + yl + 22 + hl + h * 0.05), fill="#1B2358")
        gruppo("b3", (bx - 24, yb - 24, bx + bw + 24, yb + hp + 24),
               lambda: self._bottone_benv(bx, yb, bw, hp, "Inizia a registrare", "play", self._benvenuto_salta, True))
        gruppo("b4", (bx - 6, yb + hp + gp - 6, bx + bw + 6, yb + hp + gp + hs + 6),
               lambda: self._bottone_benv(bx, yb + hp + gp, bw, hs, "Guarda la demo", "demo", self._benvenuto_demo))
        gruppo("b5", (bx - 6, yb + hp + 2 * gp + hs - 6, bx + bw + 6, yb + ttot + 6),
               lambda: self._bottone_benv(bx, yb + hp + 2 * gp + hs, bw, hs, "Leggi la guida", "libro", self._benvenuto_guida))

        lw = min(bw, 220.0)
        lx = bx + (bw - lw) / 2

        def lingua():
            cv.create_line(px(bx), px(yb + yl), px(bx + bw), px(yb + yl), fill="#1B2358")
            self._selettore_lingua(lx, yb + yl + 22, lw, hl)
        gruppo("b6", (bx - 6, yb + yl - 6, bx + bw + 6, yb + yl + 22 + hl + 6), lingua)
        self._lm_aperto = False
        self._lm_flag = False
        cv.bind("<Button-1>", self._lm_clic_fuori, add="+")

        self.root.bind("<Return>", lambda _e: self._benvenuto_salta())
        self.root.bind("<Escape>", lambda _e: self._lm_chiudi() if self._lm_aperto else self._benvenuto_salta())
        self.cfg["benvenuto_visto"] = True  # il benvenuto non deve tornare, qualunque scelta si faccia
        self.cfg["lingua"] = LINGUA
        salva_config(self.cfg)
        try:
            self.root.focus_force()
        except tk.TclError:
            pass
        if self.cfg.get("animazioni", True) and not getattr(self, "_benv_senza_anim", False):
            self._benv_entra(bande)
        self._benv_senza_anim = False

    # ------------------------------------------------------------------ lingua
    def _selettore_lingua(self, x, y, w, h):
        """Pillola «globo · Italiano ⌄»: un clic apre l'elenco delle lingue."""
        px = self._px
        W, H, R = px(w), px(h), px(h / 2)
        n = self._foto(_capa_rr(W, H, R, (255, 255, 255, 13), (140, 150, 255, 62)))
        o = self._foto(_capa_rr(W, H, R, (255, 255, 255, 30), (160, 170, 255, 110)))
        it = self.cv.create_image(px(x), px(y), image=n, anchor="nw")
        fl = img_bandiera(LINGUA, max(10, px(h * 0.42)))
        ic = self.cv.create_image(px(x + h * 0.5) + fl.width // 2, px(y + h / 2), anchor="center", image=self._foto(fl))
        nome = dict(LINGUE)[LINGUA]
        tx = self.cv.create_text(px(x + h * 0.5) + fl.width + px(12), px(y + h / 2), text=nome, anchor="w",
                                 font=("Segoe UI", int(max(11, min(15, h * 0.32)))), fill="#E6EAFF")
        fr = self.cv.create_image(px(x + w - h * 0.5), px(y + h / 2), anchor="center",
                                  image=self._foto(img_icona_benv("giu", px(h * 0.34), (170, 180, 255))))
        self._lm_pos = (x, y, w, h)

        def apri(_e):
            self._lm_flag = True
            if self._lm_aperto:
                self._lm_chiudi()
            else:
                self._lm_apri()
        self._mani((it, ic, tx, fr),
                   entra=lambda _e: (self.cv.itemconfig(it, image=o), self.cv.config(cursor="hand2")),
                   esce=lambda _e: (self.cv.itemconfig(it, image=n), self.cv.config(cursor="")),
                   click=apri)

    def _lm_apri(self):
        """L'elenco delle lingue, sotto la pillola (o sopra, se sotto non c'è posto)."""
        x, y, w, h = self._lm_pos
        px, cv = self._px, self.cv
        rh = h * 1.0
        tot = rh * len(LINGUE) + 12
        yy = y + h + 8 if y + h + 8 + tot < self.h - 10 else y - 8 - tot
        self._lm_aperto = True
        cv.create_image(px(x), px(yy), anchor="nw", tags=("lmenu",),
                        image=self._foto(_capa_rr(px(w), px(tot), px(16), (13, 19, 52, 246), (140, 150, 255, 90))))
        for i, (cod, nome) in enumerate(LINGUE):
            ry = yy + 6 + i * rh
            hover = self._foto(_capa_rr(px(w - 12), px(rh), px(rh / 2), (255, 255, 255, 30)))
            sel = cod == LINGUA
            vuoto = self._foto(_capa_rr(px(w - 12), px(rh), px(rh / 2), (255, 255, 255, 12 if sel else 0)))
            fondo = cv.create_image(px(x + 6), px(ry), anchor="nw", image=vuoto, tags=("lmenu",))
            fl = img_bandiera(cod, max(10, px(h * 0.42)))
            bd = cv.create_image(px(x + 22) + fl.width // 2, px(ry + rh / 2), anchor="center", tags=("lmenu",), image=self._foto(fl))
            tx = cv.create_text(px(x + 22) + fl.width + px(12), px(ry + rh / 2), text=nome, anchor="w", tags=("lmenu",),
                                font=("Segoe UI Semibold" if sel else "Segoe UI", int(max(11, min(15, h * 0.32)))), fill="#E6EAFF")
            ck = None
            if sel:
                ck = cv.create_image(px(x + w - 28), px(ry + rh / 2), anchor="center", tags=("lmenu",),
                                     image=self._foto(img_icona_benv("spunta", px(h * 0.4), (157, 180, 255))))

            def scegli(_e, c=cod):
                self._lm_flag = True
                self._cambia_lingua(c)
            self._mani((fondo, bd, tx) + ((ck,) if ck else ()),
                       entra=lambda _e, f=fondo, hv=hover: (cv.itemconfig(f, image=hv), cv.config(cursor="hand2")),
                       esce=lambda _e, f=fondo, v=vuoto: (cv.itemconfig(f, image=v), cv.config(cursor="")),
                       click=scegli)

    def _lm_chiudi(self):
        self._lm_aperto = False
        try:
            self.cv.delete("lmenu")
        except tk.TclError:
            pass

    def _lm_clic_fuori(self, _e=None):
        if self._lm_flag:         # il clic era su un elemento del selettore: ci pensa lui
            self._lm_flag = False
            return
        if getattr(self, "_lm_aperto", False):
            self._lm_chiudi()

    def _cambia_lingua(self, codice):
        """Cambia lingua subito, senza chiudere niente: si ridisegna la schermata che si sta guardando."""
        if codice == LINGUA:
            self._lm_chiudi()
            return
        imposta_lingua(codice)
        self.cfg["lingua"] = LINGUA
        salva_config(self.cfg)
        if self.scena == "benvenuto":
            self._benv_senza_anim = True
            self._scena_benvenuto()
        elif self.scena == "impostazioni":
            self._scena_impostazioni()
        else:
            self._ridisegna()

    def _imposta_lingua(self, nome):
        for cod, n in LINGUE:
            if n == nome:
                self._cambia_lingua(cod)
                return

    def _benv_entra(self, bande):
        """Entrata: ogni blocco si dissolve e sale, uno dopo l'altro (0,5 secondi a blocco)."""
        cv, tok = self.cv, self._anim_tok
        try:
            W, H = self._px(self.w), self._px(self.h)
            fondo = self.base.convert("RGBA")
            dy = self._px(26)
            ovs = []
            for i, (tag, (x0, y0, x1, y1)) in enumerate(bande):
                box = (max(0, self._px(x0)), max(0, self._px(y0)), min(W, self._px(x1)), min(H, self._px(y1) + dy))
                it = cv.create_image(box[0], box[1], anchor="nw", tags=("anim",))
                cv.move(tag, 0, dy)
                ovs.append({"tag": tag, "crop": fondo.crop(box), "it": it, "off": dy, "ritardo": 0.12 * i})
        except Exception:
            _log.exception("Animazione del benvenuto non avviata")
            return
        t0 = time.time()
        refs = []

        def passo():
            if tok != self._anim_tok or self.scena != "benvenuto":
                return
            t = time.time() - t0
            fine = True
            del refs[:]
            for o in ovs:
                e = min(1.0, max(0.0, (t - o["ritardo"]) / 0.5))
                e = 1 - (1 - e) ** 3
                if e < 1.0:
                    fine = False
                im = o["crop"].copy()
                im.putalpha(int(255 * (1 - e)))
                foto = self._ImageTk.PhotoImage(im)
                refs.append(foto)
                cv.itemconfigure(o["it"], image=foto)
                nuovo = int(dy * (1 - e))
                cv.move(o["tag"], 0, nuovo - o["off"])
                o["off"] = nuovo
            if fine:
                cv.delete("anim")
            else:
                self.root.after(14, passo)
        passo()

    def _benv_esci(self, azione=None):
        """Uscita: tutto si dissolve (0,3 secondi), poi la finestra torna normale e si apre la Home."""
        if getattr(self, "_benv_uscendo", False) or self.scena != "benvenuto":
            return
        self._benv_uscendo = True
        self._anim_tok += 1   # ferma l'entrata, se è ancora in corso

        def finisci():
            self._benv_uscendo = False
            try:   # la Home prende la misura che ha la finestra ora (se l'hai allargata, resta larga)
                ww, hh = round(self.root.winfo_width() / self.k), round(self.root.winfo_height() / self.k)
                if abs(ww - BENV_W) <= 2 and abs(hh - BENV_H) <= 2:   # misura iniziale: la Home ha la sua
                    ww, hh = LARG_LATERALE + 570, self._h_base()
                imposta_extra(max(0, ww - (LARG_LATERALE + 570)))
                self.extra_h = max(0, hh - self._h_base())
            except Exception:
                pass
            self._scena_avvio()
            if azione:
                self.root.after(300, azione)   # la demo o la guida si aprono davanti alla Home, non sotto al benvenuto

        if not self.cfg.get("animazioni", True):
            finisci()
            return
        try:
            cv = self.cv
            W, H = self._px(self.w), self._px(self.h)
            fondo = self.base.convert("RGBA")
            it = cv.create_image(0, 0, anchor="nw", tags=("anim",))
        except Exception:
            _log.exception("Animazione di uscita del benvenuto non avviata")
            finisci()
            return
        t0 = time.time()
        refs = []

        def passo():
            t = min(1.0, (time.time() - t0) / 0.30)
            fondo.putalpha(int(255 * t * t * (3 - 2 * t)))
            foto = self._ImageTk.PhotoImage(fondo)
            del refs[:]
            refs.append(foto)
            cv.itemconfigure(it, image=foto)
            if t < 1.0:
                self.root.after(14, passo)
            else:
                finisci()
        passo()

    def _benvenuto_demo(self):
        self._benv_esci(self._demo)

    def _benvenuto_guida(self):
        self._benv_esci(self._guida)

    def _benvenuto_salta(self):
        self._benv_esci()

    def _demo(self, _e=None, ancora: str = ""):
        if self.rec is not None or self.scena == "rec":
            return
        if not apri_demo(ancora):
            try:
                self._msg("Non riesco ad aprire la demo nel browser.", False)
            except Exception:
                pass

    # ---- scelta del programma da registrare ----
    def _scena_app(self, tmp=None):
        """Cosa registrare: tutto, solo alcuni programmi (si spuntano) oppure tutto tranne alcuni."""
        c = self.c
        if tmp is None:
            tmp = {"modo": self.filtro_app["modo"], "app": set(self.filtro_app["app"])}
        self._tmp_filtro = tmp
        self._scena("app", LARG_PAG, self._h_vis())
        self.root.title(f"Cosa registrare · {APP}")
        self._pannello_laterale()
        self._campo_bg(CX, 202, CW, 214)
        self._sfondo_pronto()
        self._navigazione("home")

        self._link(CX, 24, "‹  Indietro", self._scena_avvio, font=FONT)
        self._aiuto(CX + CW - 9, 31, "programma")
        self._testo(CX, 58, "Cosa registrare", FONT_T)
        nomi = {"tutto": "Tutto", "solo": "Solo queste", "tranne": "Tutto tranne"}
        self._pillole(CX, 100, list(nomi.values()), nomi[tmp["modo"]], self._cambia_modo_filtro, w=100, h=32, gap=6)
        spiega = {"tutto": "Registra tutto quello che fai sullo schermo.",
                  "solo": "Spunta i programmi da registrare. Quello che fai negli altri non viene salvato.",
                  "tranne": "Spunta i programmi da NON registrare. Il resto viene registrato."}
        self._testo(CX, 146, spiega[tmp["modo"]], FONT_S, c["mut"], width=CW)
        self._etichetta(CX, 184, "Programmi aperti")

        # programmi aperti + quelli già scelti ma ora chiusi (così non spariscono dalla scelta)
        voci = {}
        for exe, titolo in elenca_app():
            titolo = titolo if len(titolo) <= 56 else titolo[:55] + "…"
            voci[exe.lower()] = f"{exe}  —  {titolo}"
        for a in sorted(tmp["app"]):
            voci.setdefault(a, f"{a}  —  (non aperto)")
        self._app_chiavi = sorted(voci, key=str.lower)
        lb = self._lista(208, 202, x=CX + 6, w=CW - 31)
        lb.config(selectmode="multiple")
        for i, k in enumerate(self._app_chiavi):
            lb.insert("end", voci[k])
            if k in tmp["app"]:
                lb.selection_set(i)
        if tmp["modo"] == "tutto":  # niente da scegliere: la lista resta visibile ma spenta
            lb.config(state="disabled", fg=c["mut"])
        self.lb_app = lb

        self._bottone(CX, 428, 150, 32, "Aggiorna elenco", lambda: self._scena_app(self._leggi_filtro_tmp()), font=FONT)
        self._bottone(CX, 472, CW, 44, "Fatto", self._conferma_app, primario=True)
        self.t_msg = self._testo(CX, 524, "", FONT_S, c["err"], width=CW)
        self.root.bind("<Return>", lambda _e: self._conferma_app())
        self.root.bind("<Escape>", lambda _e: self._scena_avvio())

    def _leggi_filtro_tmp(self):
        """Porta nella scelta provvisoria i programmi spuntati adesso in lista."""
        t = self._tmp_filtro
        try:
            t["app"] = {self._app_chiavi[int(i)] for i in self.lb_app.curselection()}
        except Exception:
            pass
        return t

    def _cambia_modo_filtro(self, nome):
        t = self._leggi_filtro_tmp()
        t["modo"] = {"Tutto": "tutto", "Solo queste": "solo", "Tutto tranne": "tranne"}[nome]
        self._scena_app(t)

    def _conferma_app(self):
        if self.scena != "app":
            return
        t = self._leggi_filtro_tmp()
        if t["modo"] == "solo" and not t["app"]:
            self.cv.itemconfig(self.t_msg, text="Spunta almeno un programma, oppure scegli «Tutto».")
            return
        if t["modo"] == "tranne" and not t["app"]:
            t["modo"] = "tutto"  # niente da escludere = si registra tutto
        self.filtro_app = {"modo": t["modo"], "app": sorted(t["app"]) if t["modo"] != "tutto" else []}
        self._scena_avvio()

    # ---- impostazioni ----
    def _scena_impostazioni(self, pagina=None):
        """Impostazioni a gruppi, come sul telefono: in alto l'elenco (con icona, nome e un riassunto), cliccando si
        apre la pagina del gruppo che scorre da destra. pagina: None = dove sei adesso, «hub» = l'elenco."""
        era_qui = self.scena == "impostazioni"
        prima = getattr(self, "_imp_pagina", None) if era_qui else None
        if pagina is None:
            nuova = prima
        else:
            nuova = None if pagina == "hub" else pagina
        cambia = era_qui and nuova != prima
        self._imp_pagina = nuova
        if not era_qui or cambia:
            self._dig_conf = False
            self._imp_y = 0
        slide = cambia and bool(self.cfg.get("animazioni", True))
        if slide:
            self._slide_att = "avanti" if nuova is not None else "indietro"   # il canvas vecchio resta sotto finché la pagina nuova non ha finito di scorrere
        try:
            vis = self._h_vis()
            self._slide_pend = slide
            self._scena("impostazioni", LARG_PAG, vis)
            self.root.title(f"Impostazioni · {APP}")
            self._pannello_laterale()
            costruisci = {None: self._imp_hub, "registrazione": self._imp_registrazione, "aspetto": self._imp_aspetto,
                          "progetti": self._imp_progetti, "avvisi": self._imp_avvisi, "agg": self._imp_agg,
                          "qualita": self._imp_qualita}.get(nuova, self._imp_hub)
            contenuto, tot = costruisci()
            self._sfondo_pronto()
            self._navigazione("impostazioni")
            self._aiuto(CX + CW - 9, 31, "qualita" if nuova == "qualita" else "impostazioni")
            contenuto()
            self.root.bind("<Escape>", lambda _e: self._scena_impostazioni("hub") if self._imp_pagina else self._scena_avvio())
            self._scorri_scena(tot, vis, self._imp_y if era_qui and not cambia else 0)
        except Exception:
            self._slide_att = False   # se qualcosa va storto non resta niente «in scorrimento»
            self._butta_vecchi()
            raise
        if slide:
            self._slide_avvia(avanti=nuova is not None)

    # ---- animazione: la pagina nuova scorre da destra (avanti) o quella vecchia esce verso destra (indietro) ----
    def _slide_avvia(self, avanti):
        vecchio = self._vecchi_cv[-1][0] if self._vecchi_cv else None
        nuovo = self.cv
        if vecchio is None or vecchio is nuovo:
            self._slide_fine({}, nuovo, vecchio)
            return
        tok = self._anim_tok
        stato = {}
        try:
            Wp, Hp = max(2, self.root.winfo_width()), max(2, self.root.winfo_height())
            L = self._px(LARG_LATERALE) + 1
            mobile = nuovo if avanti else vecchio     # quello che si muove (la barra laterale resta ferma)
            if not avanti:
                tk.Misc.lower(nuovo, vecchio)          # sotto (Canvas.lower sposterebbe i disegni, non il canvas)
            mobile.configure(scrollregion=(0, 0, Wp, Hp))
            stato.update(Wp=Wp, L=L, mobile=mobile, t0=time.time())
            self._slide_pos(stato, Wp - L if avanti else 0)
        except Exception:
            _log.exception("Scorrimento non avviato")
            self._slide_fine(stato, nuovo, vecchio)
            return

        def passo():
            if tok != self._anim_tok:
                self._slide_fine(stato, nuovo, vecchio)
                return
            try:
                t = min(1.0, (time.time() - stato["t0"]) / SLIDE_SEC)
                e = 1 - (1 - t) ** 3
                spazio = stato["Wp"] - stato["L"]
                self._slide_pos(stato, int(round(spazio * (1 - e if avanti else e))))
                if t >= 1.0:
                    self._slide_fine(stato, nuovo, vecchio)
                    return
                self.root.after(12, passo)
            except Exception:
                _log.exception("Errore nello scorrimento")
                self._slide_fine(stato, nuovo, vecchio)

        passo()

    def _slide_pos(self, stato, off):
        """Mostra la pagina mobile spostata di off pixel verso destra, tagliata alla barra laterale."""
        m, L, Wp = stato["mobile"], stato["L"], stato["Wp"]
        m.place_configure(x=L + off, y=0, width=-(L + off), relwidth=1, relheight=1)
        m.xview_moveto(L / float(Wp))

    def _slide_fine(self, stato, nuovo, vecchio):
        if nuovo is not self.cv:   # uno scorrimento già superato da una pagina più nuova: ci pensa quella
            return
        self._slide_att = False
        try:
            nuovo.place_configure(x=0, y=0, width=0, relwidth=1, relheight=1)   # la pagina nuova torna sempre a posto
            nuovo.xview_moveto(0)
            nuovo.configure(scrollregion="")
            nuovo.delete("ombra")
        except Exception:
            pass
        self._butta_vecchi()

    # ---- pezzi comuni delle Impostazioni ----
    def _imp_testata(self, titolo, hub):
        if hub:
            self._testo(CX, 36, "Impostazioni", FONT_H1)
            return
        self._bottone_indietro(CX, 22)
        self._testo(CX + 54, 42, titolo, FONT_T2, anchor="w")

    def _bottone_indietro(self, x, y):
        """Tondino con la freccia indietro (disegnata a mano)."""
        c = self.c
        D_ = self._px(40)
        n = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro"], c["vetro_bordo"]))
        o = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro_hover"], c["vetro_bordo"]))
        fr = self._foto(img_icona_imp("indietro", self._px(22), _rgb(c["fg"])))
        it = self.cv.create_image(self._px(x), self._px(y), image=n, anchor="nw")
        ic = self.cv.create_image(self._px(x + 20), self._px(y + 20), image=fr, anchor="center")

        def entra(_e):
            self.cv.itemconfig(it, image=o)
            self.cv.config(cursor="hand2")

        def esce(_e):
            self.cv.itemconfig(it, image=n)
            self.cv.config(cursor="")
        self._mani((it, ic), entra=entra, esce=esce, click=lambda _e: self._scena_impostazioni("hub"))

    def _imp_card(self, y0, altezze):
        """Un riquadro con più righe: disegna lo sfondo e le righe di separazione (dopo _sfondo_pronto vanno i testi)."""
        ys = [y0]
        for h in altezze:
            ys.append(ys[-1] + h)
        self._rr(CX, ys[0], CX + CW, ys[-1], 18, self.c["card"], self.c["card_bordo"])
        return ys

    def _imp_linee(self, ys, x0=None):
        for y in ys[1:-1]:
            self.cv.create_line(self._px(x0 if x0 is not None else CX + 20), self._px(y), self._px(CX + CW - 20), self._px(y),
                                fill=self.c["linea"])

    def _riga_menu(self, ys, i, icona, colori, titolo, sotto, cmd, pallino=False):
        """Una riga dell'elenco: icona in un tondo colorato, nome, riassunto e freccina."""
        c = self.c
        y, h = ys[i], ys[i + 1] - ys[i]
        W_, H_ = self._px(CW - 12), self._px(h - 6)
        vuoto = self._foto(_capa_rr(W_, H_, self._px(14)))
        passa = self._foto(_capa_rr(W_, H_, self._px(14), c["vetro"]))
        it = self.cv.create_image(self._px(CX + 6), self._px(y + 3), image=vuoto, anchor="nw")
        ic = self.cv.create_image(self._px(CX + 38), self._px(y + h / 2),
                                  image=self._foto(img_pallino_imp(icona, self._px(40), colori)), anchor="center")
        ty = y + h / 2 - (10 if sotto else 0)
        t = self._testo(CX + 70, ty, titolo, ("Segoe UI", 11), anchor="w")
        parti = [it, ic, t]
        if sotto:
            parti.append(self._testo(CX + 70, y + h / 2 + 11, self._ellissi(sotto, CW - 130), FONT_S, c["mut"], anchor="w"))
        if pallino:   # «novità»: pallino rosso accanto al nome
            parti.append(self.cv.create_image(self._px(CX + CW - 52), self._px(y + h / 2), anchor="center",
                                              image=self._foto(_capa_rr(self._px(10), self._px(10), self._px(5), c["rec"]))))
        parti.append(self.cv.create_image(self._px(CX + CW - 26), self._px(y + h / 2), anchor="center",
                                          image=self._foto(img_icona_imp("avanti", self._px(18), _rgb(c["mut"])))))

        def entra(_e):
            self.cv.itemconfig(it, image=passa)
            self.cv.config(cursor="hand2")

        def esce(_e):
            self.cv.itemconfig(it, image=vuoto)
            self.cv.config(cursor="")
        self._mani(tuple(parti), entra=entra, esce=esce, click=lambda _e, f=cmd: f())

    # ---- l'elenco ----
    def _imp_hub(self):
        c = self.c
        moz = self.cfg.get("jpeg_motore") == "mozjpeg"
        riass_q = f"MozJPEG · {modalita_attive(self.cfg)['MozJPEG']['qualita']}" if moz else "Standard"
        yA = self._imp_card(108, (74,))
        yB = self._imp_card(yA[-1] + 16, (68, 68))
        yC = self._imp_card(yB[-1] + 16, (68, 68, 68))
        yD = self._imp_card(yC[-1] + 16, (68,))
        tema = "Scuro" if self.tema == "scuro" else "Chiaro"
        stato = (f"Nuova versione {self._agg['versione']} disponibile" if self._agg
                 else (self._agg_stato or f"Versione {VERSION}"))

        def contenuto():
            self._imp_testata("", True)
            self._riga_menu(yA, 0, "agg", ((61, 111, 255), (127, 66, 247)), "Info", stato,
                            lambda: self._scena_impostazioni("agg"), pallino=bool(self._agg))
            self._riga_menu(yB, 0, "rec", ((255, 77, 90), (255, 138, 92)), "Registrazione",
                            "Testo digitato, barra, modalità avanzata", lambda: self._scena_impostazioni("registrazione"))
            self.cv.create_line(self._px(CX + 70), self._px(yB[1]), self._px(CX + CW - 20), self._px(yB[1]), fill=c["linea"])
            self._riga_menu(yB, 1, "img", ((139, 92, 246), (193, 58, 242)), "Qualità delle immagini", riass_q,
                            lambda: self._scena_impostazioni("qualita"))
            self._riga_menu(yC, 0, "tema", ((236, 72, 153), (245, 158, 11)), "Aspetto e lingua",
                            f"{tema} · {dict(LINGUE)[LINGUA]}", lambda: self._scena_impostazioni("aspetto"))
            self.cv.create_line(self._px(CX + 70), self._px(yC[1]), self._px(CX + CW - 20), self._px(yC[1]), fill=c["linea"])
            self._riga_menu(yC, 1, "cartelle", ((245, 158, 11), (249, 115, 22)), "Cartelle e backup",
                            self.cfg.get("cartella_radice", ""), lambda: self._scena_impostazioni("progetti"))
            self.cv.create_line(self._px(CX + 70), self._px(yC[2]), self._px(CX + CW - 20), self._px(yC[2]), fill=c["linea"])
            self._riga_menu(yC, 2, "avvisi", ((245, 176, 32), (245, 158, 11)), "Notifiche e avvisi",
                            "Nuove versioni e possibili errori", lambda: self._scena_impostazioni("avvisi"))
            self._riga_menu(yD, 0, "demo", ((34, 197, 94), (20, 184, 166)), "Demo interattiva",
                            "Si apre nel browser", self._demo)
        return contenuto, yD[-1] + 30

    # ---- Registrazione ----
    def _imp_registrazione(self):
        c = self.c
        X0, X1 = CX + 20, CX + CW - 20
        dig_on = bool(self.cfg.get("registra_testo_digitato", True))
        conf = bool(getattr(self, "_dig_conf", False)) and dig_on
        avviso = ("Se lo spegni, le lettere che digiti non vengono salvate: nei passi e in «Cerca» "
                  "ci saranno solo pallini (•••) e dopo non si potranno più recuperare.")
        righe_av = self._righe_testo(avviso, X1 - X0) if conf else 0
        altezze = (42 + 15 * righe_av + 58 if conf else 62, 62, 86)
        ys = self._imp_card(96, altezze)

        def contenuto():
            self._imp_testata("Registrazione", False)
            self._imp_linee(ys)
            ry = lambda i: ys[i] + altezze[i] / 2
            # testo digitato: acceso = le lettere finiscono nei passi; spento = solo pallini (con avviso prima di spegnere)
            if conf:
                self._testo(X0, ys[0] + 16, "Testo digitato", FONT)
                self._testo(X0, ys[0] + 42, avviso, FONT_S, c["err"], width=X1 - X0)
                yb = ys[0] + 42 + 15 * righe_av + 10
                self._bottone(X0, yb, 100, 32, "Annulla", self._dig_annulla, primario=True, font=FONT)
                self._bottone(X0 + 108, yb, 170, 32, "Sì, non registrare", self._dig_spegni, font=FONT)
            else:
                if dig_on:
                    self._testo(X0, ry(0), "Testo digitato", FONT, anchor="w")
                else:
                    self._testo(X0, ys[0] + 16, "Testo digitato", FONT)
                    self._testo(X0, ys[0] + 40, "Al posto delle lettere: •••", FONT_S, c["err"])
                self._pillole(X1 - 136, ry(0) - 16, ["Sì", "No"], "Sì" if dig_on else "No", self._imposta_dig,
                              w=64, h=32, gap=8)
            self._testo(X0, ry(1), "Nascondi barra", FONT, anchor="w")
            self._pillole(X1 - 136, ry(1) - 16, ["Sì", "No"], "Sì" if self.cfg.get("nascondi_barra", True) else "No",
                          self._imposta_barra, w=64, h=32, gap=8)
            # macchine virtuali: spento di default. Se lo accendi compare «Avvia registrazione avanzata» nella Home
            self._testo(X0, ys[2] + 14, "Modalità avanzata", FONT)
            self._testo(X0, ys[2] + 36, "Aggiunge «Avvia registrazione avanzata»: salva anche i cambi di schermata.", FONT_S,
                        c["mut"], width=X1 - X0 - 150)
            self._pillole(X1 - 136, ry(2) - 16, ["Sì", "No"], "Sì" if self.cfg.get("modalita_vm", False) else "No",
                          self._imposta_vm, w=64, h=32, gap=8)
        return contenuto, ys[-1] + 36

    # ---- Aspetto e lingua ----
    def _imp_aspetto(self):
        c = self.c
        X0, X1 = CX + 20, CX + CW - 20
        altezze = (62, 62, 70)
        ys = self._imp_card(96, altezze)

        def contenuto():
            self._imp_testata("Aspetto e lingua", False)
            self._imp_linee(ys)
            ry = lambda i: ys[i] + altezze[i] / 2
            self._testo(X0, ry(0), "Tema", FONT, anchor="w")
            self._pillole(X1 - 168, ry(0) - 16, ["Scuro", "Chiaro"], self.tema.capitalize(), self._imposta_tema,
                          w=80, h=32, gap=8)
            self._testo(X0, ry(1), "Lingua", FONT, anchor="w")
            self._pillole(X1 - 200, ry(1) - 16, [n for _c, n in LINGUE], dict(LINGUE)[LINGUA], self._imposta_lingua,
                          w=96, h=32, gap=8)
            # se la finestra si perde (troppo grande, fuori dallo schermo, menu chiuso) basta questo
            self._testo(X0, ys[2] + 16, "Finestra", FONT)
            self._testo(X0, ys[2] + 38, "Dimensione, posizione e menu come all'inizio.", FONT_S, c["mut"], width=X1 - X0 - 150)
            self._bottone(X1 - 130, ry(2) - 17, 130, 34, "Reimposta", self._reimposta_finestra, font=FONT)
        return contenuto, ys[-1] + 36

    # ---- Qualità delle immagini ----
    def _imp_qualita(self):
        c = self.c
        X0, X1 = CX + 20, CX + CW - 20
        moz = self.cfg.get("jpeg_motore") == "mozjpeg"
        altezze = (62, 84, 84, 62) if moz else (62,)
        ys = self._imp_card(96, altezze)
        q = _limita(self.cfg.get("moz_qualita"), 10, 90, 30)
        sc = _limita(self.cfg.get("moz_scala"), 50, 100, 100)

        def contenuto():
            self._imp_testata("Qualità delle immagini", False)
            self._imp_linee(ys)
            self._testo(X0, ys[0] + 31, "Metodo", FONT, anchor="w")
            self._pillole(X1 - 248, ys[0] + 15, ["Standard", "MozJPEG"], "MozJPEG" if moz else "Standard",
                          self._imposta_motore, w=120, h=32, gap=8)
            if not moz:
                self._testo(X0, ys[-1] + 18, "MozJPEG crea immagini molto più leggere a parità di nitidezza.",
                            FONT_S, c["mut"], width=X1 - X0)
                return
            t_q = self._testo(X0, ys[1] + 18, f"Qualità: {q}", FONT)
            self._cursore(X0, ys[1] + 46, X1 - X0, 10, 90, q, 5,
                          lambda v: self.cv.itemconfig(t_q, text=f"Qualità: {v}"),
                          lambda v: self._salva_moz("moz_qualita", v))
            t_s = self._testo(X0, ys[2] + 18, f"Dimensione: {sc}%", FONT)
            self._cursore(X0, ys[2] + 46, X1 - X0, 50, 100, sc, 5,
                          lambda v: self.cv.itemconfig(t_s, text=f"Dimensione: {v}%"),
                          lambda v: self._salva_moz("moz_scala", v))
            self._testo(X0, ys[3] + 31, "Colori", FONT, anchor="w")
            self._pillole(X1 - 200, ys[3] + 15, ["4:2:0", "4:4:4"], "4:4:4" if self.cfg.get("moz_444") else "4:2:0",
                          self._imposta_444, w=96, h=32, gap=8)
            self._testo(X0, ys[-1] + 18, "Per il testo piccolo: qualità 30, dimensione 100%, 4:4:4.", FONT_S, c["mut"],
                        width=X1 - X0)
            if cjpeg_percorso() is None:
                self._testo(X0, ys[-1] + 44, "MozJPEG non è incluso in questa copia: userò il metodo standard.",
                            FONT_S, c["err"], width=X1 - X0)
        return contenuto, ys[-1] + 90

    # ---- Cartelle e backup ----
    def _imp_progetti(self):
        c = self.c
        X0, X1 = CX + 20, CX + CW - 20
        altezze = (80, 62, 62)
        ys = self._imp_card(96, altezze)

        def contenuto():
            self._imp_testata("Cartelle e backup", False)
            self._imp_linee(ys)
            ry = lambda i: ys[i] + altezze[i] / 2
            self._testo(X0, ys[0] + 16, "Cartella dei progetti", FONT)   # il percorso lungo si accorcia in mezzo
            self.t_root = self._testo(X0, ys[0] + 46, self._ellissi(self.cfg.get("cartella_radice", ""), 330), FONT_S, c["mut"])
            self._bottone(X1 - 84, ys[0] + 24, 84, 32, "Cambia…", self._scegli_root, font=FONT)
            massimo = str(int(self.cfg.get("backup_massimo", BACKUP_MASSIMO)))
            opzioni = ["5", "10", "20", "50"]
            self._testo(X0, ry(1), "Backup da tenere", FONT, anchor="w")
            self._pillole(X1 - 194, ry(1) - 16, opzioni, massimo if massimo in opzioni else "10", self._imposta_backup,
                          w=44, h=32, gap=6)
            self._testo(X0, ry(2), "Backup cancellati", FONT, anchor="w")
            self._bottone(X1 - 130, ry(2) - 17, 130, 34, "Gestisci   ›", self._scena_backup, font=FONT)
        return contenuto, ys[-1] + 36

    # ---- Notifiche e avvisi ----
    def _imp_avvisi(self):
        c = self.c
        X0, X1 = CX + 20, CX + CW - 20
        altezze = (62, 70, 70)
        ys = self._imp_card(96, altezze)

        def contenuto():
            self._imp_testata("Notifiche e avvisi", False)
            self._imp_linee(ys)
            ry = lambda i: ys[i] + altezze[i] / 2
            # solo un avviso: niente viene scaricato o sostituito da solo
            self._testo(X0, ry(0), "Avvisami delle nuove versioni", FONT, anchor="w")
            self._pillole(X1 - 136, ry(0) - 16, ["Sì", "No"], "Sì" if self.cfg.get("aggiornamenti", True) else "No",
                          self._imposta_agg, w=64, h=32, gap=8)
            self._testo(X0, ys[1] + 14, "Anche con una finestrella", FONT)
            self._testo(X0, ys[1] + 36, "Appena c'è una versione nuova si apre a schermo, oltre che in «Notifiche».", FONT_S,
                        c["mut"], width=X1 - X0 - 150)
            self._pillole(X1 - 136, ry(1) - 16, ["Sì", "No"], "Sì" if self.cfg.get("agg_popup", True) else "No",
                          self._imposta_agg_popup, w=64, h=32, gap=8)
            self._testo(X0, ys[2] + 14, "Avvisami dei possibili errori", FONT)
            self._testo(X0, ys[2] + 36, "In «Notifiche», come invito a segnalarli. Nei log restano sempre.", FONT_S,
                        c["mut"], width=X1 - X0 - 150)
            self._pillole(X1 - 136, ry(2) - 16, ["Sì", "No"], "Sì" if self.cfg.get("notifiche_errori", True) else "No",
                          self._imposta_not_err, w=64, h=32, gap=8)
        return contenuto, ys[-1] + 36

    # ---- Aggiornamento software: pagina «invitante» con le novità ----
    def _imp_agg(self):
        c = self.c
        X0, X1 = CX + 20, CX + CW - 20
        nuova = self._agg
        note = []   # (versione, [righe]) delle versioni più nuove della tua
        if nuova:
            for v, righe in (nuova.get("note") or [])[:3]:
                note.append((str(v), [str(r) for r in righe][:6]))
        y_banner, h_banner = 96, 190
        y_card = y_banner + h_banner + 16
        if nuova and note:
            h_card = 22 + 26
            for v, righe in note:
                h_card += 24 + sum(max(1, self._righe_testo("•  " + r, X1 - X0 - 4)) * 16 + 4 for r in righe) + 8
            h_card += 4
        else:
            h_card = 92
        self._rr(CX, y_card, CX + CW, y_card + h_card, 18, c["card"], c["card_bordo"])
        y_btn = y_card + h_card + 20

        def contenuto():
            self._imp_testata("Info", False)
            # banner con sfumatura (come la copertina di un aggiornamento)
            ban = self.cv.create_image(self._px(CX), self._px(y_banner), anchor="nw", image=self._foto(
                img_banner_agg(self._px(CW), self._px(h_banner), _rgb(c["acc1"]), _rgb(c["acc2"]))))
            bianco = "#ffffff"
            if nuova:
                self._testo(CX + 26, y_banner + 28, "NUOVA VERSIONE", FONT_SB, "#dfe6ff")
                self._testo(CX + 26, y_banner + 44, nuova["versione"], ("Segoe UI Semibold", 44), bianco)
                self._testo(CX + 26, y_banner + 142, f"Hai la {VERSION}  ·  versione stabile", FONT, "#e7ecff")
            else:
                self.cv.create_image(self._px(CX + 46), self._px(y_banner + 56), anchor="center",
                                     image=self._foto(img_icona_imp("spunta", self._px(54), (255, 255, 255))))
                self._testo(CX + 26, y_banner + 92, "Sei aggiornato", ("Segoe UI Semibold", 22), bianco)
                self._testo(CX + 26, y_banner + 148, f"Versione {VERSION}", FONT, "#e7ecff")
            # novità
            if nuova and note:
                y = y_card + 20
                self._testo(X0, y, "Cosa cambia", FONT_B)
                y += 30
                for v, righe in note:
                    self._testo(X0, y, f"Versione {v}", FONT_SB, c["acc1"] if self.tema == "chiaro" else "#9db4ff")
                    y += 24
                    for r in righe:
                        n = max(1, self._righe_testo("•  " + r, X1 - X0 - 4))
                        self._testo(X0 + 2, y, "•  " + r, FONT_S, c["fg"], width=X1 - X0 - 4)
                        y += n * 16 + 4
                    y += 8
            elif nuova:
                self._testo(X0, y_card + 22, "Cosa cambia", FONT_B)
                self._testo(X0, y_card + 50, "Tutte le novità sono nella pagina della versione.", FONT_S, c["mut"])
            else:
                self._testo(X0, y_card + 22, "Stato", FONT_B)
                self._testo(X0, y_card + 48, self._agg_stato or "Un controllo al giorno su GitHub, solo versioni stabili.",
                            FONT_S, c["mut"], width=X1 - X0)
                ult = float(self.cfg.get("agg_ultimo", 0) or 0)
                if ult:
                    self._testo(X0, y_card + 68, "Ultimo controllo: " + time.strftime("%d/%m/%Y %H:%M", time.localtime(ult)),
                                FONT_S, c["mut"])
            # pulsanti
            if nuova:
                m = (CW - 12) / 2
                self._bottone(CX, y_btn, m, 46, "Scarica ora", self._agg_scarica, primario=True, font=FONT_B)
                self._bottone(CX + m + 12, y_btn, m, 46, "Più tardi", lambda: self._scena_impostazioni("hub"), font=FONT_B)
                self._link(CX + CW / 2, y_btn + 62, "Salta questa versione", self._agg_salta_qui, anchor="n", font=FONT_S)
            else:
                self._bottone(CX, y_btn, CW, 46, "Controlla ora", lambda: self._agg_controlla(True), primario=True, font=FONT_B)
        return contenuto, y_btn + 110

    def _agg_salta_qui(self):
        if self._agg:
            self._not_rimuovi("agg-" + self._agg["versione"])   # segna la versione come saltata e toglie la notifica
        self._agg = None
        self._scena_impostazioni("hub")

    # ------------------------------------------------------------------ aggiornamenti (solo avviso)
    def _agg_avvio(self):
        """Controllo automatico: al massimo uno ogni AGG_OGNI_ORE ore e solo se l'impostazione è accesa."""
        if self.in_chiusura or not self.cfg.get("aggiornamenti", True):
            return
        if time.time() - float(self.cfg.get("agg_ultimo", 0) or 0) < AGG_OGNI_ORE * 3600:
            return
        self._agg_controlla(False)

    def _agg_controlla(self, manuale):
        if self._agg_ris is not None:   # un controllo è in corso, o ha già un risultato che sta per essere letto
            self._agg_manuale = self._agg_manuale or manuale
            return
        self._agg_manuale = manuale
        self._agg_ris = "in corso"
        self._agg_stato = "Controllo in corso…"
        if manuale and self.scena == "impostazioni":
            self._scena_impostazioni()

        def lavoro():
            try:
                self._agg_ris = ("ok", cerca_aggiornamento())
            except Exception as e:  # nessuna rete, GitHub irraggiungibile, repository privato…: è normale, non è un errore
                _log.info("controllo aggiornamenti non riuscito (senza internet è normale): %s", e)
                self._agg_ris = ("errore", None)
        threading.Thread(target=lavoro, daemon=True).start()
        self.root.after(400, self._agg_attendi)

    def _agg_attendi(self):
        if self.in_chiusura:
            return
        ris = self._agg_ris
        if ris == "in corso":
            self.root.after(400, self._agg_attendi)
            return
        if ris is None:   # un altro giro di controllo ha già letto il risultato
            return
        self._agg_ris = None
        stato, rel = ris
        if stato == "ok":
            self.cfg["agg_ultimo"] = time.time()   # solo se ha risposto: se manca internet si riprova al prossimo avvio
            salva_config(self.cfg)
            self._agg = rel
            self._agg_stato = (f"Nuova versione {rel['versione']} disponibile." if rel
                               else f"Sei aggiornato (versione {VERSION}).")
            if not rel:
                self._not_togli_tipo("agg")
            else:
                saltata = self.cfg.get("agg_ignorata") == rel["versione"] and not self._agg_manuale
                if saltata or not self.cfg.get("aggiornamenti", True):
                    self._agg = None   # hai scelto «Salta questa versione»: non la riproporre da sola
                else:
                    nuova = not any(n["id"] == "agg-" + rel["versione"] for n in self._notifiche)
                    self._not_aggiungi({"id": "agg-" + rel["versione"], "tipo": "agg",
                                        "dati": {"versione": rel["versione"], "url": rel["url"], "note": rel.get("note") or []}})
                    if nuova and not self._agg_manuale and self.cfg.get("agg_popup", True):
                        self._agg_pop_pendente = True   # controllo automatico: oltre alla notifica, la finestrella
        else:
            self._agg_stato = "Non riesco a controllare (manca internet?)."
        if self.scena == "impostazioni":
            self._scena_impostazioni()
        elif self.scena == "avvio" and self._agg_pop_pendente:
            self._agg_popup()   # se sei altrove (registrazione, impostazioni…) comparirà quando torni alla Home

    def _agg_scarica(self):
        if self._agg:
            webbrowser.open(self._agg["url"])

    def _agg_popup(self):
        """Finestrella sopra la Home: c'è una versione stabile più nuova. Sfondo che si scurisce e scheda che sale."""
        if not self._agg or self.scena != "avvio" or self._pop_att or self.rec is not None:
            return
        self._pop_att = True
        self._agg_pop_pendente = False
        self._pop_tok += 1
        tok = self._pop_tok
        c, cv = self.c, self.cv
        Wc, Hc = self._px(self.w), self._px(self.h)
        self._pop_fin = [i for i in cv.find_all() if cv.type(i) == "window"]   # la casella del nome starebbe sopra
        for i in self._pop_fin:
            cv.itemconfigure(i, state="hidden")
        dim = cv.create_image(0, 0, anchor="nw", tags=("popup",))
        for ev in ("<Button-1>", "<Double-Button-1>"):
            cv.tag_bind(dim, ev, lambda _e: "break")   # niente clic sulla schermata sotto

        v = self._agg["versione"]
        testo = ("È uscita una versione stabile. Scaricala e metti il nuovo file al posto di quello che usi ora: "
                 "le tue registrazioni non si toccano.")
        cw = 340
        righe = self._righe_testo(testo, cw - 48, FONT)
        h_c = 24 + 40 + 16 + 18 * righe + 16 + 48 + 8 + 36 + 18 + 18 + 20
        x0 = (self.w - cw) / 2
        y0 = max(20, (self.h - h_c) / 2)
        n0 = cv.find_all()[-1]
        ombra = self._foto(_capa_rr(self._px(cw), self._px(h_c), self._px(18),
                                    _mix(_rgb(c["grad"][0]), _rgb(c["fg"]), .10) + (255,), c["card_bordo"]))
        cv.create_image(self._px(x0), self._px(y0), image=ombra, anchor="nw")
        logo = self._foto(icona_pil(self._px(40)))
        cv.create_image(self._px(x0 + 24), self._px(y0 + 24), image=logo, anchor="nw")
        self._testo(x0 + 24 + 52, y0 + 34, "Nuova versione disponibile", FONT_B, anchor="w")
        self._testo(x0 + 24 + 52, y0 + 56, f"{v}  ·  tu hai la {VERSION}", FONT_S, c["mut"], anchor="w")
        y = y0 + 24 + 40 + 16
        self._testo(x0 + 24, y, testo, FONT, c["fg"], width=cw - 48)
        y += 18 * righe + 16
        self._bottone(x0 + 24, y, cw - 48, 48, "Scarica", self._agg_pop_scarica, primario=True)
        self._bottone(x0 + 24, y + 56, cw - 48, 36, "Ricordamelo dopo", self._agg_pop_dopo, font=FONT)
        self._link(x0 + 24, y + 92 + 18, "Salta questa versione", self._agg_pop_salta)
        self._link(x0 + cw - 24, y + 92 + 18, "Disattiva gli avvisi", self._agg_pop_disattiva, anchor="ne")
        for i in cv.find_all():
            if i > n0:
                cv.addtag_withtag("popup", i)
                cv.addtag_withtag("popc", i)
        self.root.bind("<Return>", lambda _e: self._agg_pop_scarica())
        self.root.bind("<Escape>", lambda _e: self._agg_pop_dopo())

        # entrata: lo sfondo si scurisce e la scheda sale di qualche pixel (0,22 secondi)
        dy = self._px(22)
        cv.move("popc", 0, dy)
        self._pop_refs = []
        t0 = time.time()
        stato = {"off": dy}

        def passo():
            if tok != self._pop_tok or not self._pop_att:
                return
            t = min(1.0, (time.time() - t0) / 0.22)
            e = 1 - (1 - t) ** 3
            foto = self._ImageTk.PhotoImage(Image.new("RGBA", (Wc, Hc), (4, 7, 18, int(150 * e))))
            self._pop_refs = [foto]
            cv.itemconfigure(dim, image=foto)
            nuovo = int(dy * (1 - e))
            cv.move("popc", 0, nuovo - stato["off"])
            stato["off"] = nuovo
            if t < 1.0:
                self.root.after(14, passo)
        passo()

    def _agg_pop_chiudi(self):
        self._pop_tok += 1
        self._pop_att = False
        self._agg_pop_pendente = False
        try:
            self.cv.delete("popup")
            for i in getattr(self, "_pop_fin", []):
                self.cv.itemconfigure(i, state="normal")
        except tk.TclError:
            pass
        self._pop_refs = []
        self.root.bind("<Return>", lambda _e: self._avvia())
        self.root.unbind("<Escape>")

    def _agg_pop_scarica(self):
        self._agg_pop_chiudi()
        self._agg_scarica()

    def _agg_pop_dopo(self):
        self._agg_pop_chiudi()      # se ne riparla al prossimo controllo (il giorno dopo) o da Impostazioni

    def _agg_pop_salta(self):
        if self._agg:
            self._not_rimuovi("agg-" + self._agg["versione"])   # segna la versione come saltata e toglie la notifica
        self._agg = None
        self._agg_pop_chiudi()

    def _agg_pop_disattiva(self):
        self.cfg["aggiornamenti"] = False
        salva_config(self.cfg)
        self._agg = None
        self._not_togli_tipo("agg")
        self._agg_pop_chiudi()
        self._msg("Avvisi spenti. Li riaccendi in Impostazioni.", True)

    def _imposta_agg(self, nome):
        self.cfg["aggiornamenti"] = nome == "Sì"
        if nome != "Sì":
            self._agg = None
            self._not_togli_tipo("agg")
        salva_config(self.cfg)
        self._scena_impostazioni()

    def _imposta_agg_popup(self, nome):
        self.cfg["agg_popup"] = nome == "Sì"
        salva_config(self.cfg)
        self._scena_impostazioni()

    def _imposta_not_err(self, nome):
        self.cfg["notifiche_errori"] = nome == "Sì"
        salva_config(self.cfg)
        self._scena_impostazioni()

    # ------------------------------------------------------------------ notifiche
    def _not_salva(self):
        notifiche_salva(self._notifiche)

    def _not_aggiungi(self, n, salva=True):
        """Aggiunge una notifica; se c'è già una con lo stesso id la porta in cima (e conta le ripetizioni)."""
        n.setdefault("quando", time.time())
        n["quando"] = time.time()
        vecchia = next((x for x in self._notifiche if x["id"] == n["id"]), None)
        n["n"] = 1
        if vecchia:
            self._notifiche.remove(vecchia)
            n["n"] = int(vecchia.get("n", 1)) + (1 if n["tipo"] == "errore" else 0)
        self._notifiche.insert(0, n)
        del self._notifiche[NOTIFICHE_MAX:]
        if salva:
            self._not_salva()
            self._not_aggiorna()

    def _not_aggiorna(self):
        if self.scena == "notifiche":
            self._scena_notifiche()
        else:
            self._badge()

    def _agg_da_notifiche(self):
        """Dopo un riavvio la versione nuova è ancora nelle notifiche: la riprendo da lì (per la pagina Aggiornamento)."""
        mia = versione_tupla(VERSION) or (0,)
        migliore = None
        for n in self._notifiche:
            if n.get("tipo") != "agg":
                continue
            d = n.get("dati") or {}
            v = versione_tupla(d.get("versione"))
            if v and v > mia and (migliore is None or v > migliore[0]):
                migliore = (v, d)
        if migliore and not self._agg:
            d = migliore[1]
            self._agg = {"versione": str(d["versione"]), "tag": "v" + str(d["versione"]), "url": str(d.get("url", "")),
                         "note": d.get("note") or []}

    def _not_pulisci_agg(self):
        """Toglie gli avvisi di versioni che hai già (o più vecchie di quella in uso)."""
        mia = versione_tupla(VERSION) or (0,)
        prima = len(self._notifiche)
        self._notifiche = [n for n in self._notifiche
                           if not (n["tipo"] == "agg" and (versione_tupla((n.get("dati") or {}).get("versione")) or (0,)) <= mia)]
        if len(self._notifiche) != prima:
            self._not_salva()

    def _not_togli_tipo(self, tipo):
        prima = len(self._notifiche)
        self._notifiche = [n for n in self._notifiche if n["tipo"] != tipo]
        if len(self._notifiche) != prima:
            self._not_salva()
            self._not_aggiorna()

    def _not_rimuovi(self, id_):
        """La X di una notifica. Per una versione nuova vuol dire «saltala»; nei log non si cancella niente."""
        n = next((x for x in self._notifiche if x["id"] == id_), None)
        if not n:
            return
        if n["tipo"] == "agg":
            self.cfg["agg_ignorata"] = (n.get("dati") or {}).get("versione", "")
            salva_config(self.cfg)
            if self._agg and self._agg.get("versione") == self.cfg["agg_ignorata"]:
                self._agg = None
        self._notifiche = [x for x in self._notifiche if x["id"] != id_]
        self._not_salva()
        self._not_aggiorna()

    def _not_tutte(self):
        for n in list(self._notifiche):
            if n["tipo"] == "agg":
                self.cfg["agg_ignorata"] = (n.get("dati") or {}).get("versione", "")
        salva_config(self.cfg)
        self._agg = None
        self._notifiche = []
        self._not_salva()
        self._not_aggiorna()

    def _not_poll(self):
        """Ogni tanto porta nelle notifiche gli errori finiti nel log (da qualunque parte del programma)."""
        if self.in_chiusura:
            return
        try:
            nuove = False
            while True:
                try:
                    titolo, dett = _coda_errori.get_nowait()
                except queue.Empty:
                    break
                if not self.cfg.get("notifiche_errori", True):
                    continue
                chiave = hashlib.sha1(f"{titolo}|{dett}".encode("utf-8", "replace")).hexdigest()[:12]
                self._not_aggiungi({"id": "err-" + chiave, "tipo": "errore", "dati": {"titolo": titolo, "dettaglio": dett}},
                                   salva=False)
                nuove = True
            if nuove:
                self._not_salva()
                self._not_aggiorna()
        except Exception:
            pass   # mai un errore dentro il controllo degli errori: farebbe girare la notifica all'infinito
        finally:
            self.root.after(1500, self._not_poll)

    def _not_testi(self, n):
        d = n.get("dati") or {}
        if n["tipo"] == "agg":
            return (f"Nuova versione {d.get('versione', '')} disponibile",
                    f"Hai la {VERSION}. È una versione stabile: scarica il nuovo file e mettilo al posto di quello che usi ora. "
                    "Le tue registrazioni non si toccano.")
        if n["tipo"] == "errore":
            return ("Trovato un possibile errore", "Se succede ancora, premi Segnala.")
        return (str(n.get("titolo", "Notifica")), str(n.get("testo", "")))

    def _not_azioni(self, n):
        if n["tipo"] == "agg":
            url = (n.get("dati") or {}).get("url", "")
            return [("Scarica", lambda u=url: webbrowser.open(u) if u.startswith("https://github.com/") else None, True)]
        if n["tipo"] == "errore":
            return [("Segnala", self._segnala, False)]
        return []

    @staticmethod
    def _quando(ts, ripetuta=1):
        try:
            t = datetime.datetime.fromtimestamp(float(ts))
        except Exception:
            return ""
        oggi = datetime.date.today()
        if t.date() == oggi:
            g = "oggi"
        elif t.date() == oggi - datetime.timedelta(days=1):
            g = "ieri"
        else:
            g = t.strftime("%d/%m")
        return f"{g} {t:%H:%M}" + (f"  ·  successo {ripetuta} volte" if ripetuta > 1 else "")

    def _bottone_x(self, x, y, d, cmd):
        """Tondino con la X (disegnata, non un carattere: così si vede su qualunque computer)."""
        c, px = self.c, self._px
        D_ = px(d)
        n = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro"], c["vetro_bordo"]))
        o = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro_hover"], c["vetro_bordo"]))
        ic = self._foto(icona_nav("x", px(d * 0.55), _rgb(c["fg"])))
        it = self.cv.create_image(px(x), px(y), image=n, anchor="nw")
        cx = self.cv.create_image(px(x + d / 2), px(y + d / 2), image=ic, anchor="center")
        self._mani((it, cx), entra=lambda _e: (self.cv.itemconfig(it, image=o), self.cv.config(cursor="hand2")),
                   esce=lambda _e: (self.cv.itemconfig(it, image=n), self.cv.config(cursor="")),
                   click=lambda _e: cmd())

    def _scena_notifiche(self, msg=None, ok=True):
        c = self.c
        era_qui = self.scena == "notifiche"
        AX, AW, eh = LARG_LATERALE + 36, CW + EXTRA_W, getattr(self, "extra_h", 0)
        carte, y = [], 108
        for n in self._notifiche:
            titolo, testo = self._not_testi(n)
            righe = self._righe_testo(testo, AW - 36 - 60, FONT_S) if testo else 0
            azioni = self._not_azioni(n)
            h = 14 + 22 + (4 + 15 * righe if righe else 0) + 24 + (44 if azioni else 0) + 6
            carte.append((n, titolo, testo, azioni, y, h))
            y += h + 12
        vuota = not carte
        tot = max(480, (y if carte else 220) + 76)
        vis = self._h_vis()
        self._scena("notifiche", LARG_PAG, vis)
        self.root.title(f"Notifiche · {APP}")
        self._pannello_laterale()
        for _n, _t, _x, _a, y0, h in carte:
            self._rr(AX, y0, AX + AW, y0 + h, 14, c["card"], c["card_bordo"])
        if vuota:
            self._rr(AX, 108, AX + AW, 196, 14, c["card"], c["card_bordo"])
        self._sfondo_pronto()
        self._navigazione("notifiche")
        self._aiuto(AX + AW - 9, 31, "notifiche")
        self._testo(AX, 46, "Notifiche", FONT_T)
        self.t_msg = self._testo(AX, 78, "Novità e possibili problemi. Tutto resta anche nei log.", FONT_S, c["mut"], width=AW - 120)
        if carte:
            self._link(AX + AW, 78, "Cancella tutte", self._not_tutte, anchor="ne")
        if vuota:
            self._testo(AX + AW / 2, 152, "Nessuna notifica.", FONT, c["mut"], anchor="center")
        for n, titolo, testo, azioni, y0, h in carte:
            colore = c["ok"] if n["tipo"] == "agg" else c["err"]
            D_ = self._px(10)
            self.cv.create_image(self._px(AX + 20), self._px(y0 + 25), anchor="center",
                                 image=self._foto(_capa_rr(D_, D_, D_ // 2, _rgb(colore) + (255,))))
            self._testo(AX + 36, y0 + 14, titolo, FONT_B)
            yy = y0 + 14 + 22
            if testo:
                self._testo(AX + 36, yy + 4, testo, FONT_S, c["mut"], width=AW - 36 - 60)
                yy += 4 + 15 * self._righe_testo(testo, AW - 36 - 60, FONT_S)
            self._testo(AX + 36, yy + 4, self._quando(n.get("quando"), int(n.get("n", 1))), FONT_S, c["mut"])
            yy += 24
            bx = AX + 36
            for etichetta, cmd, primario in azioni:
                self._bottone(bx, yy + 4, 130, 34, etichetta, cmd, primario=primario, font=FONT)
                bx += 138
            self._bottone_x(AX + AW - 42, y0 + 10, 30, lambda i=n["id"]: self._not_rimuovi(i))
        if msg:
            self._msg(msg, ok)
        self.root.bind("<Escape>", lambda _e: self._scena_avvio())
        self._scorri_scena(tot, vis, self._imp_y if era_qui else 0)

    def _reimposta_finestra(self):
        """Riporta la finestra come all'inizio (misura, posizione, menu aperto). Non tocca nient'altro."""
        try:
            self.root.state("normal")
        except tk.TclError:
            pass
        self.cfg["barra_chiusa"] = False
        salva_config(self.cfg)
        imposta_barra(False)
        imposta_extra(0)
        self.extra_h = 0
        self._anim_forza = True
        self._scena_impostazioni()
        self._posiziona(self._px(self.w), self._px(self.h), "centro")

    def _scorri_scena(self, tot, vis, y0=0):
        """Se il contenuto è più alto della finestra (schermi bassi), lo si scorre con rotellina e barra a destra."""
        if tot <= vis + 32:   # sforamento minimo (solo il margine in fondo): niente barra, non vale la pena scorrere
            self._imp_y = 0
            return
        # I riquadri disegnati nello sfondo non scorrerebbero: li rifaccio come immagini a parte (che scorrono),
        # e nello sfondo lascio solo il fondo e la barra laterale.
        try:
            ids = self.cv.find_all()
            W, H = self._px(self.w), self._px(self.h)
            fondo = img_sfondo(W, H, self.c)
            resto = []
            for box, r, f, o in self._rr_log:
                if box[0] <= 0 and box[2] <= self._px(LARG_LATERALE) + 1:
                    rr_su(fondo, box, r, f, o, 1)
                else:
                    resto.append((box, r, f, o))
            nuovo = self._ImageTk.PhotoImage(fondo)
            self._refs.append(nuovo)
            self.cv.itemconfigure(ids[0], image=nuovo)
            for box, r, f, o in resto:
                foto = self._ImageTk.PhotoImage(_capa_rr(box[2] - box[0], box[3] - box[1], r, f, o, 1))
                self._refs.append(foto)
                it = self.cv.create_image(box[0], box[1], image=foto, anchor="nw")
                self.cv.tag_lower(it, ids[1])
        except Exception:
            _log.exception("Sfondo scorrevole non preparato")
        ids = self.cv.find_all()
        for i in ids[1:]:  # il primo è lo sfondo, che resta fermo; la barra laterale ("fisso") resta ferma anche lei
            if "fisso" not in self.cv.gettags(i):
                self.cv.addtag_withtag("scorri", i)
        tot_px, vis_px = self._px(tot), self._px(vis)
        massimo = tot_px - vis_px
        stato = {"y": 0}

        def vai(y):
            y = max(0, min(massimo, int(y)))
            if y != stato["y"]:
                self.cv.move("scorri", 0, stato["y"] - y)
                stato["y"] = y
            self._imp_y = y / self.k if self.k else y
            barra.imposta(y / tot_px, (y + vis_px) / tot_px)

        barra = BarraTema(self, self.w - 13, 10, vis - 20, lambda f: vai(f * tot_px))
        self.root.bind_all("<MouseWheel>", lambda e: vai(stato["y"] - (e.delta / 120) * self._px(48)))
        vai(self._px(y0))

    # ---- gestione backup (elenco, ripristina, apri, elimina) ----
    def _bk_cartella(self) -> Path:
        return Path(self.cfg.get("cartella_radice", "")) / CARTELLA_BACKUP

    def _scena_backup(self, msg=None, ok=True, sel=0):
        c = self.c
        self._scena("backup", LARG_PAG, self._h_vis())
        self.root.title(f"Backup · {APP}")
        self._pannello_laterale()
        self._campo_bg(CX, 126, CW, 190)
        self._sfondo_pronto()
        self._navigazione("impostazioni")
        self._bk_conf = None
        self._bk_gen = getattr(self, "_bk_gen", 0) + 1

        self._link(CX, 24, "‹  Indietro", lambda: self._scena_impostazioni("progetti"), font=FONT)
        self._aiuto(CX + CW - 9, 31, "backup")
        self._testo(CX, 58, "Backup", FONT_T)
        self._backup = sincronizza_indice(self._bk_cartella())
        totale = sum(int(v.get("byte", 0)) for v in self._backup)
        n = len(self._backup)
        self._etichetta(CX, 104, f"{n} backup · {formatta_dim(totale)}" if n else "Nessun backup")

        lb = self._lista(132, 178, x=CX + 6, w=CW - 31)
        for v in self._backup:
            titolo = str(v.get("titolo") or v.get("progetto") or v["cartella"])
            titolo = titolo if len(titolo) <= 40 else titolo[:39] + "…"
            lb.insert("end", f"{data_breve(v.get('data'))}  ·  {titolo}")
        self.lb_bk = lb
        self.t_bk = self._testo(CX, 326, "", FONT_S, c["mut"], width=CW)
        if self._backup:
            lb.selection_set(min(sel, n - 1))
            lb.see(min(sel, n - 1))
            lb.bind("<<ListboxSelect>>", lambda _e: self._bk_dettaglio())
            lb.bind("<Double-Button-1>", lambda _e: self._bk_apri())
            self._bk_dettaglio()
        else:
            self._testo(CX + CW / 2, 220, "Qui compaiono le registrazioni annullate.", FONT_S,
                        c["mut"], anchor="center", justify="center")

        self._bottone(CX, 376, 244, 44, "Ripristina", self._bk_ripristina, primario=True)
        self._bottone(CX + 256, 376, 244, 44, "Apri", self._bk_apri)
        _it, self._bk_tx_el = self._bottone(CX, 428, 244, 36, "Elimina", self._bk_elimina, font=FONT)
        self._bottone(CX + 256, 428, 244, 36, "Apri cartella", self._bk_apri_cartella, font=FONT)
        self.t_msg = self._testo(CX, 478, "", FONT_S, c["ok"], width=CW)
        if msg:
            self._msg(msg, ok)
        self.root.bind("<Return>", lambda _e: self._bk_ripristina())
        self.root.bind("<Escape>", lambda _e: self._scena_impostazioni())

    def _bk_sel(self):
        if self.scena != "backup" or not self._backup:
            return None
        sel = self.lb_bk.curselection()
        return self._backup[int(sel[0])] if sel else None

    def _bk_dettaglio(self):
        v = self._bk_sel()
        self._bk_azzera_conferma()
        if not v:
            return
        motivo = MOTIVI_BACKUP.get(v.get("motivo"), "Backup")
        passi = int(v.get("passi", 0))
        quanti = "1 passo" if passi == 1 else f"{passi} passi"
        self.cv.itemconfig(self.t_bk, text=f"{motivo}  ·  {quanti}  ·  {formatta_dim(int(v.get('byte', 0)))}\n"
                                           f"Progetto «{v.get('progetto') or v['cartella']}»")

    def _bk_azzera_conferma(self, gen=None):
        if gen is not None and gen != getattr(self, "_bk_gen", None):
            return
        if self.scena != "backup" or not getattr(self, "_bk_conf", None):
            return
        self._bk_conf = None
        try:
            self.cv.itemconfig(self._bk_tx_el, text="Elimina")
        except tk.TclError:
            pass

    def _bk_nessuno(self):
        self._msg("Scegli un backup dalla lista." if self._backup else "Non ci sono backup.", ok=False)

    def _bk_ripristina(self):
        v = self._bk_sel()
        if not v:
            self._bk_nessuno()
            return
        try:
            dest = ripristina_backup(self._bk_cartella(), v["cartella"], Path(self.cfg.get("cartella_radice", "")))
        except Exception as e:
            _log.exception("Errore nel ripristinare il backup")
            self._msg(f"Non riesco a ripristinare: {e}", ok=False)
            return
        self._scena_backup(msg=f"Ripristinato come «{dest.name}».")

    def _bk_apri(self):
        v = self._bk_sel()
        if not v:
            self._bk_nessuno()
            return
        d = self._bk_cartella() / v["cartella"]
        try:
            os.startfile(d / "index.html" if (d / "index.html").is_file() else d)
        except Exception as e:
            self._msg(f"Non riesco ad aprirlo: {e}", ok=False)
            return
        self._msg("Aperto.")

    def _bk_apri_cartella(self):
        bk = self._bk_cartella()
        try:
            bk.mkdir(parents=True, exist_ok=True)
            os.startfile(bk)
        except Exception as e:
            self._msg(f"Non riesco ad aprire la cartella: {e}", ok=False)

    def _bk_elimina(self):
        v = self._bk_sel()
        if not v:
            self._bk_nessuno()
            return
        if self._bk_conf != v["cartella"]:  # primo clic: chiedo conferma, il secondo elimina
            self._bk_conf = v["cartella"]
            self.cv.itemconfig(self._bk_tx_el, text="Sicuro? Elimina")
            self._msg("Si elimina per sempre. Clicca di nuovo per confermare.", ok=False)
            gen = self._bk_gen
            self.root.after(5000, lambda: self._bk_azzera_conferma(gen))
            return
        try:
            elimina_backup(self._bk_cartella(), v["cartella"])
        except Exception as e:
            _log.exception("Errore nell'eliminare il backup")
            self._bk_azzera_conferma()
            self._msg(f"Non riesco a eliminarlo: {e}", ok=False)
            return
        sel = int(self.lb_bk.curselection()[0]) if self.lb_bk.curselection() else 0
        self._scena_backup(msg="Backup eliminato.", sel=sel)

    # ---- compressione JPEG (Standard / MozJPEG) ----
    def _cursore(self, x, y, w, vmin, vmax, valore, step, al_cambio, al_rilascio):
        """Cursore trascinabile disegnato sul canvas. al_cambio(v) durante il trascinamento, al_rilascio(v) alla fine."""
        c = self.c
        px = self._px
        cy = px(y + 10)
        x0, x1 = px(x), px(x + w)
        r = px(9)
        traccia = self.cv.create_line(x0, cy, x1, cy, width=px(8), fill=c["linea"], capstyle="round")
        piena = self.cv.create_line(x0, cy, x0, cy, width=px(8), fill=c["acc1"], capstyle="round")
        pallino = self.cv.create_oval(0, 0, 1, 1, fill=c["acc1"], outline=c["acc_fg"], width=px(2))
        stato = {"v": valore}

        def disegna(v):
            xv = x0 + (v - vmin) / (vmax - vmin) * (x1 - x0)
            self.cv.coords(piena, x0, cy, xv, cy)
            self.cv.coords(pallino, xv - r, cy - r, xv + r, cy + r)

        def da_evento(e):
            v = vmin + (e.x - x0) / max(1, (x1 - x0)) * (vmax - vmin)
            v = int(round(v / step) * step)
            v = max(vmin, min(vmax, v))
            if v != stato["v"]:
                stato["v"] = v
                disegna(v)
                al_cambio(v)

        def rilascia(_e):
            al_rilascio(stato["v"])

        for o in (traccia, piena, pallino):
            self.cv.tag_bind(o, "<Button-1>", da_evento)
            self.cv.tag_bind(o, "<B1-Motion>", da_evento)
            self.cv.tag_bind(o, "<ButtonRelease-1>", rilascia)
            self.cv.tag_bind(o, "<Enter>", lambda _e: self.cv.config(cursor="hand2"))
            self.cv.tag_bind(o, "<Leave>", lambda _e: self.cv.config(cursor=""))
        disegna(valore)

    def _scena_compressione(self):
        """La qualità delle immagini è una pagina delle Impostazioni (scorre come le altre)."""
        self._scena_impostazioni("qualita")

    def _salva_moz(self, chiave, valore):
        self.cfg[chiave] = int(valore)
        salva_config(self.cfg)

    def _imposta_motore(self, nome):
        self.cfg["jpeg_motore"] = "mozjpeg" if nome == "MozJPEG" else "standard"
        attive = modalita_attive(self.cfg)
        if self.cfg.get("modalita_corrente") not in attive:  # es. era «Normale» e ora c'è solo Minima/MozJPEG
            self.cfg["modalita_corrente"] = "MozJPEG" if "MozJPEG" in attive else "Normale"
        salva_config(self.cfg)
        self._scena_impostazioni("qualita")

    def _imposta_444(self, nome):
        self.cfg["moz_444"] = nome == "4:4:4"
        salva_config(self.cfg)
        self._scena_impostazioni("qualita")

    def _imposta_tema(self, nome):
        global TEMA_HTML
        self.tema = nome.lower()
        TEMA_HTML = self.tema
        self.cfg["tema"] = self.tema
        salva_config(self.cfg)
        self._scena_impostazioni()

    def _imposta_backup(self, nome):
        self.cfg["backup_massimo"] = int(nome)
        salva_config(self.cfg)
        self._scena_impostazioni()

    def _imposta_vm(self, nome):
        self.cfg["modalita_vm"] = nome == "Sì"
        salva_config(self.cfg)
        self._scena_impostazioni()

    def _imposta_barra(self, nome):
        self.cfg["nascondi_barra"] = nome == "Sì"
        salva_config(self.cfg)
        self._scena_impostazioni()

    def _imposta_dig(self, nome):
        """Sì: riaccende subito. No: prima compare l'avviso (la riga si allarga) e si spegne solo se confermi."""
        if nome == "Sì":
            self._dig_conf = False
            self.cfg["registra_testo_digitato"] = True
            salva_config(self.cfg)
        elif self.cfg.get("registra_testo_digitato", True):
            self._dig_conf = True
        else:
            return
        self._scena_impostazioni()

    def _dig_spegni(self):
        self._dig_conf = False
        self.cfg["registra_testo_digitato"] = False
        salva_config(self.cfg)
        self._scena_impostazioni()

    def _dig_annulla(self):
        self._dig_conf = False
        self._scena_impostazioni()

    def _scegli_root(self):
        iniziale = self.cfg.get("cartella_radice") or str(Path.home())
        d = filedialog.askdirectory(title=tr("Scegli la cartella dei progetti"), parent=self.root,
                                    mustexist=False, initialdir=iniziale if Path(iniziale).exists() else str(Path.home()))
        if d:
            self.cfg["cartella_radice"] = str(Path(d))
            salva_config(self.cfg)
            self.cv.itemconfig(self.t_root, text=self._ellissi(self.cfg["cartella_radice"], 330))

    # ---- guida (si apre nel browser; F1 solo prima della registrazione) ----
    def _guida(self, _e=None, ancora: str = ""):
        if self.rec is not None or self.scena == "rec":
            return
        if not apri_guida(ancora):
            try:
                self._msg("Non riesco ad aprire la guida nel browser.", False)
            except Exception:
                pass

    # ---- sezioni: le schede (cartelle vere su disco) ----
    def _scena_sezioni(self, msg=None, ok=True, sposta=None):
        """Le cartelle delle sezioni. Con sposta=<registrazione> è la stessa schermata, ma in «modalità sposta»:
        un riquadro in alto lo dice, e un clic su una sezione ci mette dentro la registrazione."""
        c = self.c
        self._sposta_att = sposta
        radice = self._radice()
        schede = [(d.name, d.name, conta_progetti(d), colore_sezione(d)) for d in elenca_sezioni(radice)]
        sciolti = conta_progetti(radice)
        if sciolti or sposta is not None:  # i progetti che stanno fuori da ogni sezione (anche quelli di prima) non si perdono
            schede.insert(0, ("", "Senza sezione", sciolti, "#94a3b8"))
        n_schede = len(schede) + 1  # l'ultima è «Nuova sezione»
        AX, AW, eh = LARG_LATERALE + 36, CW + EXTRA_W, getattr(self, "extra_h", 0)   # tutta l'area utile, non solo i 500 centrali
        gap, ch, y0 = 13, 104, 108
        colonne = max(3, -(-(AW + gap) // (250 + gap)))   # più larga la finestra, più cartelle per riga
        cw = (AW - gap * (colonne - 1)) / colonne
        righe = (n_schede + colonne - 1) // colonne
        y_fine = y0 + righe * (ch + gap)
        tot = max(480, y_fine + 76)
        vis = self._h_vis()
        self._scena("sezioni", LARG_PAG, vis)
        self.root.title(f"{'Sposta in…' if sposta is not None else 'Sezioni'} · {APP}")
        self._pannello_laterale()
        if sposta is not None:   # riquadro colorato: si vede subito che qui si sta SPOSTANDO
            self._rr(AX, 14, AX + AW, 92, 16, _rgb(c["acc1"]) + (52,), _rgb(c["acc2"]) + (230,))
        self._sfondo_pronto()
        self._navigazione("sezioni")

        if sposta is not None:
            self._testo(AX + 20, 26, "Sposta in…", FONT_T)
            self._testo(AX + 20, 62, self._ellissi(f"Dove metto «{sposta.name}»?", AW - 190), FONT_S, c["fg"])
            self._link(AX + AW - 18, 40, "‹  Annulla", lambda: self._scena_sezione(self.sez_att), anchor="e", font=FONT)
        else:
            self._testo(AX, 26, "Sezioni", FONT_T)
            self._aiuto(AX + AW - 9, 36, "sezioni")
            self._testo(AX, 58, "Raggruppa le registrazioni, per esempio una materia o un progetto.", FONT_S, c["mut"])
            self._testo(AX, 84, "Scegli una sezione per aprire le sue registrazioni.", FONT_S, c["mut"])

        W_, H_ = self._px(cw), self._px(ch)
        n_img = self._foto(_capa_rr(W_, H_, self._px(16), c["card"], c["card_bordo"]))
        h_img = self._foto(_capa_rr(W_, H_, self._px(16), c["vetro_hover"], _rgb(c["acc2"]) + (255,)))
        v_n = self._foto(_capa_rr(W_, H_, self._px(16), None, c["vetro_bordo"]))
        if sposta is not None:   # in modalità sposta ogni cartella ha il bordo colorato
            n_img = self._foto(_capa_rr(W_, H_, self._px(16), c["card"], _rgb(c["acc2"]) + (150,)))
        for i in range(n_schede):
            x = AX + (i % colonne) * (cw + gap)
            y = y0 + (i // colonne) * (ch + gap)
            nuova = i == n_schede - 1
            it = self.cv.create_image(self._px(x), self._px(y), image=v_n if nuova else n_img, anchor="nw")
            if nuova:
                cosa = [self._testo(x + cw / 2, y + 40, "+", ("Segoe UI Light", 26), c["mut"], anchor="center"),
                        self._testo(x + cw / 2, y + 74, "Nuova sezione", FONT, c["mut"], anchor="center")]
                if sposta is not None:
                    cmd = lambda _e: self._scena_nome_sezione(lambda: self._scena_sezioni(sposta=sposta),
                                                              lambda d: self._sposta_in(sposta, d.name))
                else:
                    cmd = lambda _e: self._scena_nome_sezione(self._scena_sezioni, self._dopo_nuova_da_sezioni)
            else:
                chiave, titolo, quanti, colore = schede[i]
                icona = self._foto(icona_cartella_piena(self._px(44), self._px(36), _rgb(colore)))
                cosa = [self.cv.create_image(self._px(x + 16), self._px(y + 16), image=icona, anchor="nw"),
                        self._testo(x + 16, y + 62, self._ellissi(titolo, cw - 32, FONT_B), FONT_B),
                        self._testo(x + 16, y + 82, "Vuota" if not quanti else
                                    ("1 registrazione" if quanti == 1 else f"{quanti} registrazioni"), FONT_S, c["mut"])]
                if sposta is not None:
                    cmd = lambda _e, k=chiave: self._sposta_in(sposta, k)
                else:
                    cmd = lambda _e, k=chiave: self._scena_sezione(k)
            fondo = v_n if nuova else n_img
            self._mani((it, *cosa),
                       entra=lambda _e, it=it, nuova=nuova: (self.cv.itemconfig(it, image=h_img),
                                                             self.cv.config(cursor="hand2")),
                       esce=lambda _e, it=it, fondo=fondo: (self.cv.itemconfig(it, image=fondo),
                                                            self.cv.config(cursor="")),
                       click=cmd)

        self.t_msg = self._testo(AX, y_fine + 6, "", FONT_S, c["ok"], width=AW)
        if sposta is None:
            self._link(AX, y_fine + 34, "Apri una registrazione da un'altra cartella…", self._altra_cartella)
        if msg:
            self._msg(msg, ok)
        self.root.bind("<Escape>", (lambda _e: self._scena_sezione(self.sez_att)) if sposta is not None
                       else (lambda _e: self._scena_avvio()))
        self._scorri_scena(tot, vis)

    def _dopo_nuova_da_sezioni(self, d: Path):
        self._scena_sezione(d.name, msg=f"Sezione «{d.name}» creata. Ora è vuota.")

    # ---- dentro una sezione: l'elenco delle registrazioni ----
    def _scena_sezione(self, nome="", msg=None, ok=True, sel=0):
        c = self.c
        radice = self._radice()
        cartella = radice / nome if nome else radice
        if nome and not cartella.is_dir():  # nel frattempo l'hanno tolta o rinominata
            self._scena_sezioni(msg="Quella sezione non esiste più.", ok=False)
            return
        self.sez_att = nome
        self._sez_conf = False
        self._scena("progetti", LARG_PAG, self._h_vis())
        titolo = nome or "Senza sezione"
        self.root.title(f"{titolo} · {APP}")
        self._pannello_laterale()
        AX, AW, eh = LARG_LATERALE + 36, CW + EXTRA_W, getattr(self, "extra_h", 0)   # tutta l'area utile, non solo i 500 centrali
        HB = 232 + eh                    # altezza dei riquadri: cresce con la finestra
        WL = 250 + int(EXTRA_W * 0.3)    # elenco (solo i nomi)
        XL, XS = AX, AX + WL + 12
        WS = AW - WL - 12                # scheda con le informazioni, a destra
        self._rr(XL, 118, XL + WL, 118 + HB, 12, _rgb(c["campo"]) + (255,), c["campo_bordo"])
        self._rr(XS, 118, XS + WS, 118 + HB, 12, c["card"], c["card_bordo"])
        self._sfondo_pronto()
        self._navigazione("sezioni")

        self._link(AX, 22, "‹  Sezioni", self._scena_sezioni, font=FONT)
        self._aiuto(AX + AW - 9, 30, "sezioni")
        self._testo(AX, 46, self._ellissi(titolo, AW - 150, FONT_T), FONT_T)
        self._progetti = elenca_progetti(cartella)
        n = len(self._progetti)
        self._etichetta(AX, 90, "1 registrazione" if n == 1 else f"{n} registrazioni")
        if nome:  # «Modifica» ed «Elimina» (solo se è vuota) a destra, sulla riga del conteggio
            azioni = [("Modifica", self._sezione_modifica)] + ([("Elimina", self._sezione_elimina)] if not n else [])
            x = AX + AW
            f = tkfont.Font(font=FONT_S)
            for testo, cmd in reversed(azioni):
                t = self._link(x, 90, testo, cmd, anchor="ne")
                larg = f.measure(testo)
                if testo == "Elimina":
                    self._tx_elimina = t
                    larg = f.measure("Sicuro? Elimina")  # il testo si allunga a sinistra al secondo clic
                x -= larg / self.k + 18

        lb = self._lista(124, 220 + eh, x=XL + 6, w=WL - 32)
        for d in self._progetti:
            lb.insert("end", "  " + d.name)
        self._scheda_geo = (XS, WS, HB)
        self._scheda_cache = {}
        self._scheda_foto = None
        if self._progetti:
            k = min(sel, n - 1)
            lb.selection_set(k)
            lb.see(k)
            lb.bind("<Double-Button-1>", lambda _e: self._apri_selezionato())
            lb.bind("<<ListboxSelect>>", lambda _e: self._disegna_scheda())
        self.lb = lb
        self._disegna_scheda()

        by, bw, b3 = 362 + eh, (AW - 12) / 2, (AW - 20) / 3
        self._bottone(AX, by, bw, 44, "Apri", self._apri_selezionato, primario=True)
        self._bottone(AX + bw + 12, by, bw, 44, "Riprendi", self._riprendi_selezionato)
        self._bottone(AX, by + 54, b3, 34, "Sposta in…", self._sposta_selezionato, font=FONT)
        self._bottone(AX + b3 + 10, by + 54, b3, 34, "Esporta file unico", self._esporta_unico_selezionato, font=FONT)
        self._bottone(AX + 2 * (b3 + 10), by + 54, b3, 34, "Importa…", self._importa_progetto, font=FONT)
        self.t_msg = self._testo(AX, by + 98, "", FONT_S, c["err"], width=AW)
        filtro = descrizione_filtro(self.filtro_app["modo"], self.filtro_app["app"])
        if filtro:
            self.cv.itemconfig(self.t_msg, fill=c["mut"], text=f"Riprendi registrerà: {filtro[0].lower() + filtro[1:]}.")
        if msg:
            self._msg(msg, ok)
        self.root.bind("<Return>", lambda _e: self._apri_selezionato())
        self.root.bind("<Escape>", lambda _e: self._scena_sezioni())

    def _disegna_scheda(self):
        """La scheda a destra dell'elenco: anteprima e dati della registrazione scelta."""
        if self.scena != "progetti":
            return
        c = self.c
        self.cv.delete("scheda")
        XS, WS, HB = self._scheda_geo
        def metti(it):
            self.cv.addtag_withtag("scheda", it)
            return it

        if not self._progetti:
            metti(self._testo(XS + WS / 2, 118 + HB / 2, "Ancora nessuna registrazione qui." if self.sez_att else
                              "Nessuna registrazione\nfuori dalle sezioni.", FONT_S, c["mut"], anchor="center",
                              justify="center"))
            return
        sel = self.lb.curselection()
        d = self._progetti[int(sel[0])] if sel else self._progetti[0]
        info = self._scheda_cache.get(d)
        if info is None:
            info = self._scheda_cache[d] = info_progetto(d)

        ax, aw = XS + 12, WS - 24
        ah = max(96, min(int(aw * 0.5625), HB - 136))   # anteprima più grande quando c'è spazio
        img = None
        if info["anteprima"]:
            try:
                with Image.open(info["anteprima"]) as im:
                    im = im.convert("RGB")
                    W_, H_ = self._px(aw), self._px(ah)
                    sc = max(W_ / im.width, H_ / im.height)  # riempie il riquadro, ritagliando ai bordi
                    im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.Resampling.BILINEAR)
                    l, t = (im.width - W_) // 2, 0
                    img = im.crop((l, t, l + W_, t + H_))
            except Exception:
                img = None
        if img is not None:
            self._scheda_foto = self._foto(img)
            metti(self.cv.create_image(self._px(ax), self._px(130), image=self._scheda_foto, anchor="nw"))
        else:
            metti(self._testo(ax + aw / 2, 130 + ah / 2, "Nessuna immagine", FONT_S, c["mut"], anchor="center"))
        metti(self._testo(ax, 130 + ah + 10, self._ellissi(info["nome"], aw, FONT_B), FONT_B))
        righe = [("Passi", str(info["passi"])),
                 ("Creata", data_breve(info["creato"])),
                 ("Qualità", (info["modalita"] or "—") + ("  ·  avanzata" if info["vm"] else "")),
                 ("Peso", formatta_dim(info["peso"]))]
        for i, (k_, v_) in enumerate(righe):
            y = 130 + ah + 36 + i * 20
            metti(self._testo(ax, y, k_, FONT_S, c["mut"]))
            metti(self._testo(ax + 62, y, self._ellissi(v_, aw - 62, FONT_S), FONT_S))

    def _sezione_modifica(self):
        if self.scena != "progetti" or not self.sez_att:
            return
        d = self._radice() / self.sez_att
        self._scena_nome_sezione(lambda: self._scena_sezione(self.sez_att), None, esistente=d)

    def _sezione_elimina(self):
        """Solo se è vuota. Il primo clic chiede conferma, il secondo elimina."""
        if self.scena != "progetti" or not self.sez_att:
            return
        if not self._sez_conf:
            self._sez_conf = True
            self.cv.itemconfig(self._tx_elimina, text="Sicuro? Elimina")
            self._msg("Si elimina la sezione vuota. Clicca di nuovo per confermare.", ok=False)
            self.root.after(5000, self._sezione_azzera_conferma)
            return
        try:
            elimina_sezione_vuota(self._radice() / self.sez_att)
        except (ValueError, OSError) as e:
            self._sez_conf = False
            self._msg(f"Non riesco a eliminarla: {e}", ok=False)
            return
        if self.cfg.get("sezione_corrente") == self.sez_att:
            self.cfg["sezione_corrente"] = ""
            salva_config(self.cfg)
        self._scena_sezioni(msg="Sezione eliminata.")

    def _sezione_azzera_conferma(self):
        if self.scena != "progetti" or not self._sez_conf:
            return
        self._sez_conf = False
        try:
            self.cv.itemconfig(self._tx_elimina, text="Elimina")
        except tk.TclError:
            pass

    def _sposta_selezionato(self):
        if self.scena != "progetti":
            return
        sel = self.lb.curselection()
        if not sel:
            self._msg("Scegli una registrazione dalla lista.", ok=False)
            return
        self._scena_sezioni(sposta=self._progetti[int(sel[0])])

    def _sposta_in(self, d: Path, sezione: str):
        """Sposta la registrazione nella sezione e torna all'elenco da cui eri partito."""
        try:
            dest = sposta_progetto(d, self._radice(), sezione)
        except (OSError, ValueError) as e:
            _log.exception("Errore nello spostare il progetto")
            self._scena_sezione(self.sez_att, msg=f"Non riesco a spostarla: {e}", ok=False)
            return
        a = f"«{sezione}»" if sezione else "«Senza sezione»"
        self._scena_sezione(self.sez_att, msg=f"Spostata in {a}." if dest != d else "Era già lì.")

    def _importa_progetto(self):
        """Copia nella sezione una registrazione che sta altrove (un'altra cartella, una chiavetta…)."""
        if self.scena != "progetti":
            return
        d = filedialog.askdirectory(title=tr("Scegli la cartella della registrazione da importare"), parent=self.root,
                                    mustexist=True, initialdir=str(Path.home()))
        if not d:
            return
        src = Path(d)
        if not (src / "passi.json").is_file():
            self._msg("In quella cartella non c'è un passi.json: scegli la cartella della registrazione.", ok=False)
            return
        radice = self._radice()
        arrivo = radice / self.sez_att if self.sez_att else radice
        try:
            arrivo.mkdir(parents=True, exist_ok=True)
            dest = unique_path(arrivo / src.name)
            shutil.copytree(src, dest)
        except (OSError, shutil.Error) as e:
            _log.exception("Errore nell'importare il progetto")
            self._msg(f"Non riesco a importarla: {e}", ok=False)
            return
        self._scena_sezione(self.sez_att, msg=f"Importata «{dest.name}».")

    # ---- scegliere una sezione (per la nuova registrazione, oppure dove spostare una registrazione) ----
    def _scena_scegli_sezione(self, modo, progetto=None):
        c = self.c
        radice = self._radice()
        self._sc_modo, self._sc_prog = modo, progetto
        voci = [("", "Nessuna sezione")] + [(d.name, d.name) for d in elenca_sezioni(radice)]
        self._sc_voci = voci
        attuale = nome_sezione_di(progetto, radice) if modo == "sposta" else self._sezione_corrente()
        self._scena("scegli", LARG_PAG, self._h_vis())
        self.root.title(f"Sezione · {APP}")
        self._pannello_laterale()
        AX, AW, eh = LARG_LATERALE + 36, CW + EXTRA_W, getattr(self, "extra_h", 0)   # tutta l'area utile, non solo i 500 centrali
        self._campo_bg(AX, 118, AW, 214 + eh)
        self._sfondo_pronto()
        self._navigazione("home" if modo == "home" else "sezioni")

        indietro = self._scena_avvio if modo == "home" else (lambda: self._scena_sezione(self.sez_att))
        self._link(AX, 22, "‹  Indietro", indietro, font=FONT)
        self._aiuto(AX + AW - 9, 30, "sezioni")
        if modo == "home":
            self._testo(AX, 46, "Scegli la sezione", FONT_T)
            self._testo(AX, 84, "La nuova registrazione verrà salvata in questa sezione.", FONT_S, c["mut"])
        else:
            self._testo(AX, 46, "Sposta in…", FONT_T)
            self._testo(AX, 84, self._ellissi(f"Dove metto «{progetto.name}»?", AW), FONT_S, c["mut"])
        lb = self._lista(124, 202 + eh, x=AX + 6, w=AW - 31)
        for chiave, testo in voci:
            quanti = conta_progetti(radice / chiave if chiave else radice)
            lb.insert("end", f"{testo}      {quanti}")
        k = next((i for i, (chiave, _t) in enumerate(voci) if chiave == attuale), 0)
        lb.selection_set(k)
        lb.see(k)
        lb.bind("<Double-Button-1>", lambda _e: self._scegli_sezione_ok())
        self.lb_sc = lb
        self._bottone(AX, 344 + eh, (AW - 12) / 2, 44, "Scegli" if modo == "home" else "Sposta qui", self._scegli_sezione_ok,
                      primario=True)
        self._bottone(AX + (AW - 12) / 2 + 12, 344 + eh, (AW - 12) / 2, 44, "+  Nuova sezione", self._scegli_nuova)
        self.t_msg = self._testo(AX, 404 + eh, "", FONT_S, c["err"], width=AW)
        self.root.bind("<Return>", lambda _e: self._scegli_sezione_ok())
        self.root.bind("<Escape>", lambda _e: indietro())

    def _scegli_sezione_ok(self):
        if self.scena != "scegli":
            return
        sel = self.lb_sc.curselection()
        if not sel:
            self.cv.itemconfig(self.t_msg, text="Scegli una voce dalla lista.")
            return
        self._applica_sezione(self._sc_voci[int(sel[0])][0])

    def _applica_sezione(self, sezione: str):
        if self._sc_modo == "home":
            self.cfg["sezione_corrente"] = sezione
            salva_config(self.cfg)
            self._scena_avvio()
        else:
            self._sposta_in(self._sc_prog, sezione)

    def _scegli_nuova(self):
        modo, prog = self._sc_modo, self._sc_prog
        self._scena_nome_sezione(lambda: self._scena_scegli_sezione(modo, prog),
                                 lambda d: self._applica_sezione(d.name))

    # ---- creare o modificare una sezione (nome e colore) ----
    def _scena_nome_sezione(self, annulla, dopo, esistente: Path | None = None):
        c = self.c
        self._nome_annulla, self._nome_dopo, self._nome_esist = annulla, dopo, esistente
        self._scena("sezione_nome", LARG_PAG, self._h_vis())
        self.root.title(f"{'Modifica sezione' if esistente else 'Nuova sezione'} · {APP}")
        self.var_sez = tk.StringVar(master=self.root, value=esistente.name if esistente else "")
        self._col_sez = colore_sezione(esistente) if esistente else \
            COLORI_SEZIONE[len(elenca_sezioni(self._radice())) % len(COLORI_SEZIONE)]
        self._pannello_laterale()
        self._campo_bg(CX, 126, CW, 42)
        self._sfondo_pronto()
        self._navigazione("sezioni")

        self._link(CX, 22, "‹  Indietro", annulla, font=FONT)
        self._testo(CX, 46, "Modifica sezione" if esistente else "Nuova sezione", FONT_T)
        self._etichetta(CX, 104, "Nome")
        e = self._entry(CX, 126, CW, 42, self.var_sez)
        e.focus_set()
        if esistente:
            e.select_range(0, "end")
        self._etichetta(CX, 190, "Colore")
        self._pallini = {}
        for i, col in enumerate(COLORI_SEZIONE):
            cx, cy, r = CX + 16 + i * 44, 236, 15
            o = self.cv.create_oval(self._px(cx - r), self._px(cy - r), self._px(cx + r), self._px(cy + r),
                                    fill=col, outline="", width=self._px(3))
            self._pallini[col] = o
            self._mani((o,), click=lambda _e, col=col: self._scegli_colore(col),
                       entra=lambda _e: self.cv.config(cursor="hand2"), esce=lambda _e: self.cv.config(cursor=""))
        self._scegli_colore(self._col_sez)
        self._bottone(CX, 284, 244, 46, "Salva" if esistente else "Crea", self._sezione_conferma, primario=True)
        self._bottone(CX + 256, 284, 244, 46, "Annulla", annulla)
        self.t_msg = self._testo(CX, 346, "", FONT_S, c["err"], width=CW)
        self.root.bind("<Return>", lambda _e: self._sezione_conferma())
        self.root.bind("<Escape>", lambda _e: annulla())

    def _scegli_colore(self, col):
        self._col_sez = col
        for k, o in self._pallini.items():
            self.cv.itemconfig(o, outline=self.c["fg"] if k == col else "")

    def _sezione_conferma(self):
        if self.scena != "sezione_nome":
            return
        try:
            if self._nome_esist is not None:
                vecchio = self._nome_esist.name
                d = modifica_sezione(self._nome_esist, self.var_sez.get(), self._col_sez)
                if self.cfg.get("sezione_corrente") == vecchio:
                    self.cfg["sezione_corrente"] = d.name
                    salva_config(self.cfg)
                self._scena_sezione(d.name, msg="Sezione aggiornata.")
                return
            d = crea_sezione(self._radice(), self.var_sez.get(), self._col_sez)
        except (ValueError, OSError) as e:
            self.cv.itemconfig(self.t_msg, text=str(e) if isinstance(e, ValueError) else f"Non riesco: {e}")
            return
        self._nome_dopo(d)

    def _altra_cartella(self):
        d = filedialog.askdirectory(title=tr("Scegli la cartella del progetto"), parent=self.root,
                                    mustexist=True, initialdir=self.cfg.get("cartella_radice") or str(Path.home()))
        if not d:
            return
        d = Path(d)
        if (d / "passi.json").is_file():
            self._apri_progetto(d)
        else:
            self._msg("In quella cartella non c'è un passi.json: scegli la cartella del progetto.", ok=False)

    def _apri_selezionato(self):
        if self.scena != "progetti":
            return
        sel = self.lb.curselection()
        if not sel:
            self._msg("Scegli una registrazione dalla lista.", ok=False)
            return
        self._apri_progetto(self._progetti[int(sel[0])])

    def _apri_progetto(self, d: Path):
        togli_tmp(d)
        try:  # rigenero la pagina cosi' i progetti vecchi hanno l'aspetto e le funzioni nuove
            dati = json.loads((d / "passi.json").read_text(encoding="utf-8"))
            genera_html(d, dati.get("titolo") or d.name, dati.get("passi", []),
                        dati.get("modalita", ""), dati.get("creato", ""), versione=dati.get("versione"))
        except Exception:
            _log.exception("Errore nel preparare la pagina del progetto")
        try:
            os.startfile(d / "index.html")
        except Exception as e:
            self._msg(f"Non riesco ad aprire la pagina: {e}", ok=False)
            return
        if self.scena == "progetti":
            self._msg(f"Aperto «{d.name}».")
        else:
            self._scena_sezioni(msg=f"Aperto «{d.name}».")

    def _esporta_unico_selezionato(self):
        """Crea un solo file HTML con le immagini dentro, accanto alla cartella del progetto."""
        if self.scena != "progetti":
            return
        sel = self.lb.curselection()
        if not sel:
            self._msg("Scegli una registrazione dalla lista.", ok=False)
            return
        d = self._progetti[int(sel[0])]
        # dove salvarlo lo scegli tu; dentro ci va solo il progetto selezionato
        dest = filedialog.asksaveasfilename(
            parent=self.root, title=tr(f"Salva «{d.name}» come file unico"),
            initialdir=str(d.parent), initialfile=f"{d.name}_unico.html",
            defaultextension=".html", filetypes=[(tr("Pagina HTML"), "*.html")])
        if not dest:
            return
        try:
            out = esporta_unico(d, Path(dest))
        except Exception as e:
            _log.exception("Errore nell'esportazione del file unico")
            self._msg(f"Non riesco a creare il file unico: {e}", ok=False)
            return
        mb = out.stat().st_size / 1048576
        self._msg(f"Creato «{out.name}» ({mb:.1f} MB).")
        try:
            subprocess.Popen(f'explorer /select,"{out}"')
        except Exception:
            pass

    def _riprendi_selezionato(self):
        if self.scena != "progetti":
            return
        sel = self.lb.curselection()
        if not sel:
            self._msg("Scegli una registrazione dalla lista.", ok=False)
            return
        self._riprendi_progetto(self._progetti[int(sel[0])])

    def _riprendi_progetto(self, d: Path):
        """Continua a registrare dentro un progetto già esistente (passi nuovi in fondo)."""
        if self.rec is not None:
            return
        togli_tmp(d)
        try:
            dati = json.loads((d / "passi.json").read_text(encoding="utf-8"))
            if not isinstance(dati.get("passi"), list):
                raise ValueError("passi.json non è valido")
        except Exception as e:
            self._msg(f"Non riesco a leggere il progetto: {e}", ok=False)
            return
        nome_modo = dati.get("modalita")
        attive = modalita_attive(self.cfg)
        if nome_modo not in attive:  # es. progetto fatto in «Normale» ma ora c'è MozJPEG (o viceversa)
            nome_modo = getattr(self, "var_modo", "Normale")
            if nome_modo not in attive:
                nome_modo = next(iter(attive))
        vm = bool(dati.get("vm")) and bool(self.cfg.get("modalita_vm", False))  # un progetto VM riprende come VM
        self.rec = Registratore(d, nome_modo, attive[nome_modo], self.cfg, esistente=dati,
                             filtro=dict(self.filtro_app), vm=vm)
        self.in_chiusura = False
        try:
            self.rec.avvia()
        except Exception as e:
            self.rec = None
            self._msg(f"Errore all'avvio: {e}", ok=False)
            return
        self._scena_registrazione(prima_volta=True)
        self._poll()

    # ---- avvio registrazione ----
    def _avvia(self, vm=False):
        if self.rec is not None or self.scena != "avvio":
            return
        nome = pulisci_nome(self.var_nome.get())
        if not nome:
            self._msg("Scrivi un nome per il progetto.", ok=False)
            return
        try:
            radice = self._radice()
            sez = self._sezione_corrente()
            padre = radice / sez if sez else radice
            padre.mkdir(parents=True, exist_ok=True)
            cartella = unique_path(padre / nome)  # mai su una cartella già esistente
            cartella.mkdir()
        except OSError as e:
            self._msg(f"Non riesco a creare la cartella: {e}", ok=False)
            return

        nome_modo = self.var_modo
        vm = bool(vm and self.cfg.get("modalita_vm", False))
        self.rec = Registratore(cartella, nome_modo, modalita_attive(self.cfg)[nome_modo], self.cfg,
                             filtro=dict(self.filtro_app), vm=vm)
        self.in_chiusura = False
        try:
            self.rec.avvia()
        except Exception as e:
            self.rec = None
            self._msg(f"Errore all'avvio: {e}", ok=False)
            return
        self._scena_registrazione(prima_volta=True)
        self._poll()

    # ---- barra di registrazione: piccola, senza cornice, sempre in primo piano ----
    def _cerchio(self, cx, cy, d, tag, cmd, hint):
        c = self.c
        D_ = self._px(d)
        n = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro"], c["vetro_bordo"]))
        o = self._foto(_capa_rr(D_, D_, D_ // 2, c["vetro_hover"], c["vetro_bordo"]))
        it = self.cv.create_image(self._px(cx), self._px(cy), image=n, anchor="center", tags=(tag,))

        def entra(_e):
            self._hover = True
            self.cv.itemconfig(it, image=o)
            self.cv.config(cursor="hand2")
            self.cv.itemconfig(self.t_passi, text=hint(), fill=self.c["fg"])

        def esce(_e):
            self._hover = False
            self.cv.itemconfig(it, image=n)
            self.cv.config(cursor="")
            self._aggiorna_rec()

        self._mani((tag,), entra=entra, esce=esce, click=lambda _e: cmd())
        return it

    def _icone_barra(self):
        """Disegna l'icona del pulsante pausa (cambia tra pausa e riprendi)."""
        c = self.c
        self.cv.delete("ico_btn_p")
        cx, cy = self.w - 60, 20
        tags = ("btn_p", "ico_btn_p")
        if self.rec and self.rec.paused:
            pts = [cx - 4, cy - 7, cx - 4, cy + 7, cx + 7, cy]
            self.cv.create_polygon(*[self._px(v) for v in pts], fill=c["pausa"], outline="", tags=tags)
        else:
            for dx in (-5, 2):
                self.cv.create_rectangle(self._px(cx + dx), self._px(cy - 6), self._px(cx + dx + 3), self._px(cy + 6),
                                         fill=c["fg"], width=0, tags=tags)

    def _scena_registrazione(self, prima_volta=False, ridisegna=False):
        c = self.c
        vm = bool(self.rec and self.rec.vm)
        if prima_volta:
            self.mostra_sens = False
        sens = self.mostra_sens and vm and not self.mostra_passi
        larg = BARRA_LARGA if (self.mostra_passi or sens) else BARRA_STRETTA + (34 if vm else 0)
        alt = 40 + (PASSI_ALTEZZA if self.mostra_passi else SENS_ALTEZZA if sens else 0)
        self._scena("rec", larg, alt, "rec_resta" if ridisegna else "alto_dx", senza_bordo=True)
        W, H = self._px(self.w), self._px(self.h)
        barra = (22, 31, 45) if self.tema == "scuro" else (241, 244, 250)
        self.base = Image.new("RGBA", (W, H), barra + (255,))
        self._rr(0, 0, self.w, self.h, 20, None, c["vetro_bordo"])
        self._sfondo_pronto("drag")
        # il pallino resta fisso: rosso = registro, arancione = in pausa
        self.dot = self.cv.create_oval(self._px(14), self._px(14), self._px(26), self._px(26), width=0, tags=("drag",))
        self.t_passi = self._testo(36, 20, "", FONT_SB, anchor="w")
        self.cv.addtag_withtag("drag", self.t_passi)
        x_lista, x_pausa, x_fine = larg - 94, larg - 60, larg - 26
        self._cerchio(x_lista, 20, 28, "btn_l", self._toggle_passi,
                      lambda: "Nascondi i passi" if self.mostra_passi else "Ultimi passi")
        self._icona_lista(x_lista, 20)
        if vm:   # registrazione avanzata: tasto per regolare la sensibilità
            x_sens = larg - 128
            self._cerchio(x_sens, 20, 28, "btn_s", self._toggle_sens, lambda: "Sensibilità")
            self._icona_sens(x_sens, 20)
        self._cerchio(x_pausa, 20, 28, "btn_p", self._toggle_pausa,
                      lambda: ("Riprendi" if self.rec and self.rec.paused else "Pausa")
                      + f" · {str(self.cfg.get('tasto_pausa', 'f10')).upper()}")
        self._cerchio(x_fine, 20, 28, "btn_f", self._ferma_e_chiedi,
                      lambda: f"Fine · {str(self.cfg.get('tasto_fine', 'f9')).upper()}")
        self.cv.create_rectangle(self._px(x_fine - 5), self._px(15), self._px(x_fine + 5), self._px(25),
                                 fill=c["rec"], width=0, tags=("btn_f",))
        if sens:
            self._disegna_sens(larg)
        self.cv.tag_bind("drag", "<Button-1>", self._drag_inizio)
        self.cv.tag_bind("drag", "<B1-Motion>", self._drag_muovi)
        self._ico_stato = None
        self._firma_passi = None
        self.root.attributes("-topmost", True)
        self.root.update_idletasks()
        self._aggiorna_rec()
        self._aggiorna_own_rect()
        if ridisegna:
            return  # la barra era già a posto: non cambio la visibilità negli screenshot
        self.barra_nascosta = None
        self.rec.maschera_barra = False
        if self.cfg.get("nascondi_barra", True):
            hw = hwnd_finestra(self.root)
            nascondi_da_cattura(hw, True)
            self.barra_nascosta = nascosta_da_cattura(hw)
            # se Windows non la nasconde davvero, la copro io negli screenshot
            self.rec.maschera_barra = not self.barra_nascosta
            if prima_volta:
                _log.info("Barra nascosta dagli screenshot: %s", self.barra_nascosta)

    def _icona_lista(self, cx, cy):
        """Tre righette: il pulsante degli ultimi passi."""
        for dy in (-5, 0, 5):
            self.cv.create_rectangle(self._px(cx - 6), self._px(cy + dy - 1), self._px(cx + 6), self._px(cy + dy + 1),
                                     fill=self.c["fg"], width=0, tags=("btn_l",))

    def _icona_sens(self, cx, cy):
        """Due righe con il pallino: il pulsante della sensibilità."""
        for dy, dx in ((-4, 3), (4, -3)):
            self.cv.create_line(self._px(cx - 7), self._px(cy + dy), self._px(cx + 7), self._px(cy + dy),
                                fill=self.c["fg"], width=self._px(2), tags=("btn_s",))
            self.cv.create_oval(self._px(cx + dx - 3), self._px(cy + dy - 3), self._px(cx + dx + 3),
                                self._px(cy + dy + 3), fill=self.c["fg"], width=0, tags=("btn_s",))

    def _toggle_sens(self):
        if not self.rec or self.scena != "rec" or not self.rec.vm:
            return
        if self.mostra_sens:
            self.rec.sens_vm = self._sens_orig   # chiuso senza salvare: torna il valore di prima
            self.mostra_sens = False
        else:
            self._sens_orig = self.rec.sens_vm
            self.mostra_passi = False
            self.mostra_sens = True
        self._scena_registrazione(ridisegna=True)

    def _disegna_sens(self, larg):
        """Pannello sotto la barra: slider della sensibilità (vale subito) e due tasti per tenerla."""
        c = self.c
        x0, w = 16, larg - 32
        self.cv.create_line(self._px(14), self._px(40), self._px(self.w - 14), self._px(40), fill=c["linea"])
        v0 = self.rec.sens_vm
        t_s = self._testo(x0, 52, f"Sensibilità: {v0}", FONT_SB)

        def cambia(v):
            if self.rec:
                self.rec.sens_vm = v
            self.cv.itemconfig(t_s, text=f"Sensibilità: {v}")
        self._cursore(x0, 76, w, 1, 10, v0, 1, cambia, lambda v: None)
        self._testo(x0, 100, "Meno passi", FONT_S, c["mut"])
        self._testo(larg - 16, 100, "Più passi", FONT_S, c["mut"], anchor="ne")
        bw = (w - 8) // 2
        self._bottone(x0, 126, bw, 30, "Salva", lambda: self._sens_salva(False), font=FONT_SB)
        self._bottone(x0 + bw + 8, 126, bw, 30, "Definitivo", lambda: self._sens_salva(True), primario=True,
                      font=FONT_SB)

    def _sens_salva(self, definitivo):
        """Salva = vale per questa registrazione. Definitivo = diventa anche il valore di partenza di quelle future."""
        if not self.rec or self.scena != "rec":
            return
        if definitivo:
            self.cfg["vm_sensib"] = int(self.rec.sens_vm)
            salva_config(self.cfg)
        self.mostra_sens = False
        self._scena_registrazione(ridisegna=True)

    def _toggle_passi(self):
        if not self.rec or self.scena != "rec":
            return
        if self.mostra_sens:   # un pannello alla volta: la sensibilità non salvata torna com'era
            self.rec.sens_vm = self._sens_orig
            self.mostra_sens = False
        self.mostra_passi = not self.mostra_passi
        self._scena_registrazione(ridisegna=True)

    def _disegna_passi(self):
        """Elenco degli ultimi passi sotto la barra (si aggiorna da solo quando ne arriva uno nuovo)."""
        if not self.mostra_passi or self.scena != "rec" or not self.rec:
            return
        reali = [st for st in list(self.rec.steps) if st.get("tipo") != "ripresa"][-PASSI_RIGHE:]
        firma = tuple((st.get("n"), st.get("testo"), st.get("az")) for st in reali)
        if firma == self._firma_passi:
            return
        self._firma_passi = firma
        c = self.c
        self.cv.delete("lista")
        self.cv.config(cursor="")  # se il mouse stava su una × che sparisce, il cursore non resta a manina
        x0, w_testo = 16, BARRA_LARGA - 32
        y = 46

        def nuovo(item):
            self.cv.addtag_withtag("lista", item)
            self.cv.addtag_withtag("drag", item)
            return item

        self.cv.create_line(self._px(14), self._px(40), self._px(self.w - 14), self._px(40), fill=c["linea"],
                            tags=("lista", "drag"))
        etichette = [t for t in (self.rec.descr_filtro(), "Modalità avanzata" if self.rec.vm else "") if t]
        if etichette:
            nuovo(self._testo(x0, y, self._ellissi("  ·  ".join(etichette), w_testo), FONT_S, c["mut"]))
            y += 16
        if not reali:
            nuovo(self._testo(x0, y + 4, "Ancora nessun passo", FONT_S, c["mut"]))
            return
        f1, f2 = tkfont.Font(font=FONT_SB), tkfont.Font(font=FONT_S)

        def taglia(testo, font, larghezza):
            if font.measure(testo) / self.k <= larghezza:
                return testo
            while testo and font.measure(testo + "…") / self.k > larghezza:
                testo = testo[:-1]
            return testo + "…"

        for st in reversed(reali):  # il più recente in alto
            col = _hex(AZIONI.get(st.get("az"), AZIONI["tasto"])[1])
            nuovo(self.cv.create_oval(self._px(x0), self._px(y + 5), self._px(x0 + 8), self._px(y + 13),
                                      fill=col, width=0))
            nuovo(self._testo(x0 + 16, y, taglia(f"{st.get('n')}.  {st.get('testo', '')}", f1, w_testo - 38), FONT_SB))
            nuovo(self._testo(x0 + 16, y + 16, taglia(st.get("finestra") or "", f2, w_testo - 38), FONT_S, c["mut"]))
            if self.rec.eliminabile(st):
                self._x_elimina(BARRA_LARGA - 22, y + 10, st["img"])
            y += PASSI_RIGA

    def _x_elimina(self, x, y, img):
        """Piccola × accanto a un passo: lo toglie subito (con il suo screenshot)."""
        c = self.c
        t = self._testo(x, y, "×", FONT_B, c["mut"], anchor="center")
        self.cv.addtag_withtag("lista", t)  # niente tag «drag»: un clic qui non trascina la barretta
        self._mani((t,),
                   entra=lambda _e: (self.cv.itemconfig(t, fill=c["rec"]), self.cv.config(cursor="hand2")),
                   esce=lambda _e: (self.cv.itemconfig(t, fill=c["mut"]), self.cv.config(cursor="")),
                   click=lambda _e: self.rec and self.rec.chiedi_elimina(img))

    def _drag_inizio(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag_muovi(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")
        self._aggiorna_own_rect()

    def _aggiorna_own_rect(self):
        if self.rec is None:
            return
        try:
            l, t, r, b = rettangolo_finestra(hwnd_finestra(self.root))
            self.rec.own_rect = (l - 6, t - 6, r + 6, b + 6)
            # tre punti sul bordo alto della barra (lì non c'è niente a parte il suo colore): servono a controllare
            # che Windows la stia davvero nascondendo agli screenshot
            colore = (22, 31, 45) if self.tema == "scuro" else (241, 244, 250)
            self.rec.sonda_barra = ([(l + int((r - l) * f), t + self._px(3)) for f in (.35, .5, .65)], colore)
        except Exception:
            pass

    def _aggiorna_rec(self):
        if self.scena != "rec" or not self.rec:
            return
        c = self.c
        in_pausa = self.rec.paused
        self.cv.itemconfig(self.dot, fill=c["pausa"] if in_pausa else c["rec"])
        if not self._hover:
            n = self.rec.n_passi
            testo = "1 passo" if n == 1 else f"{n} passi"
            self.cv.itemconfig(self.t_passi, text=f"In pausa · {n}" if in_pausa else testo,
                               fill=c["pausa"] if in_pausa else c["fg"])
        if in_pausa != self._ico_stato:
            self._ico_stato = in_pausa
            self._icone_barra()
        self._disegna_passi()
        self.root.title(f"{'Pausa' if in_pausa else 'REC'} · {self.rec.dir.name}")

    def _poll(self):
        if self.rec is None or self.in_chiusura:
            return
        self._tick += 1
        if self.scena == "rec":
            self._aggiorna_own_rect()
            if self.cfg.get("nascondi_barra", True) and self._tick % 8 == 0:
                nascondi_da_cattura(hwnd_finestra(self.root), True)  # lo ribadisco, per sicurezza
        while True:
            try:
                ev = self.rec.ui_events.get_nowait()
            except queue.Empty:
                break
            if self.scena != "rec":
                continue  # schermata di fine: i tasti F9 / F10 non servono
            if ev == "pausa":
                self._toggle_pausa()
            elif ev == "fine":
                self._ferma_e_chiedi()
        self._aggiorna_rec()
        self.root.after(150, self._poll)

    def _toggle_pausa(self):
        if not self.rec or self.scena != "rec":
            return
        self.rec.alterna_pausa()
        self._aggiorna_rec()

    # ---- fine: la registrazione si ferma ma non si salva finché non lo decidi ----
    def _ferma_e_chiedi(self):
        if not self.rec or self.in_chiusura or self.scena != "rec":
            return
        self._hover = True
        self.cv.itemconfig(self.t_passi, text="Salvo…", fill=self.c["fg"])
        self.root.update_idletasks()
        self.rec.sospendi()
        self._scena_fine()

    def _scena_fine(self):
        c = self.c
        n = self.rec.n_passi
        self._scena("fine", 380, 372, "centro")
        self.root.title(f"Registrazione ferma · {APP}")
        self.root.attributes("-topmost", False)
        self._campo_bg(34, 114, 312, 42)
        self._sfondo_pronto()

        self._intestazione("Registrazione ferma", "1 passo registrato" if n == 1 else f"{n} passi registrati")
        self._etichetta(34, 94, "Nome del progetto")
        self.var_fine.set(self.rec.dir.name)
        e = self._entry(34, 114, 312, 42, self.var_fine)
        e.focus_set()
        e.select_range(0, "end")
        self._bottone(34, 178, 312, 48, "Salva e apri", self._salva, primario=True)
        self._bottone(34, 236, 312, 40, "Riprendi registrazione", self._riprendi)
        self._bottone(34, 284, 312, 36, "Annulla registrazione", self._scena_annulla, font=FONT)
        self._testo(190, 332, "Invio salva  ·  Esc riprende", FONT_S, c["mut"], anchor="n")
        self.root.bind("<Return>", lambda _e: self._salva())
        self.root.bind("<Escape>", lambda _e: self._riprendi())

    def _riprendi(self):
        if not self.rec or self.in_chiusura:
            return
        self.rec.riprendi()
        self._scena_registrazione()

    # ---- annullare: chiede conferma e non cancella subito (va nel backup) ----
    def _scena_annulla(self):
        if not self.rec or self.in_chiusura:
            return
        c = self.c
        rec = self.rec
        n = rec.n_nuovi
        self._scena("annulla", 380, 330, "centro")
        self.root.title(f"Annulla registrazione · {APP}")
        self.root.attributes("-topmost", False)
        self._sfondo_pronto()
        quanti = "1 passo" if n == 1 else f"{n} passi"
        self._intestazione("Annullare la registrazione?", f"{quanti} in questa ripresa" if rec.ripresa else quanti)
        self._aiuto(337, 46, "backup")
        if rec.ripresa:
            testo = f"Tolgo solo i passi di questa ripresa: «{rec.dir.name}» resta com'era. I passi tolti vanno nei backup."
        elif n == 0:
            testo = f"Non c'è niente da salvare: la cartella vuota «{rec.dir.name}» verrà eliminata."
        else:
            testo = f"La cartella «{rec.dir.name}» va nei backup: la puoi recuperare da Impostazioni."
        self._testo(34, 100, testo, FONT_S, c["mut"], width=312)
        self._bottone(34, 176, 312, 48, "Torna indietro", self._scena_fine, primario=True)
        self._bottone(34, 232, 312, 40, "Sì, annulla", self._annulla_conferma)
        self._testo(190, 284, "Invio ed Esc tornano indietro", FONT_S, c["mut"], anchor="n")
        self.root.bind("<Return>", lambda _e: self._scena_fine())
        self.root.bind("<Escape>", lambda _e: self._scena_fine())

    def _annulla_conferma(self):
        if not self.rec or self.in_chiusura or self.scena != "annulla":
            return
        self.in_chiusura = True
        rec = self.rec
        nome = rec.dir.name
        radice = self._radice()
        massimo = int(self.cfg.get("backup_massimo", BACKUP_MASSIMO))
        ok = True
        try:
            rec.ferma()
            if rec.ripresa:
                rec.annulla_ripresa(radice, massimo)
                msg = f"Ripresa annullata: «{nome}» è com'era prima."
            elif rec.n_passi == 0:
                shutil.rmtree(rec.dir, ignore_errors=True)
                msg = "Registrazione annullata (era vuota)."
            else:
                sposta_in_backup(rec.dir, radice, "annullata", massimo)
                msg = "Registrazione annullata. La trovi nei backup."
        except Exception as e:
            _log.exception("Errore nell'annullare la registrazione")
            ok = False
            extra = ""
            try:
                rec._salva_json()
                rec.scrivi_html()
                copia_in_backup(rec.dir, radice, "errore", massimo)
                extra = " Copia di sicurezza fatta."
            except Exception:
                _log.exception("Anche la copia di sicurezza è fallita")
            msg = f"Non sono riuscito ad annullare. «{nome}» è rimasta com'era.{extra}"
        self.rec = None
        self.in_chiusura = False
        self.var_nome.set("")
        self._scena_avvio(msg=msg, ok=ok)

    def _salva(self, chiudi=False):
        if not self.rec or self.in_chiusura:
            return
        rec = self.rec
        try:
            self._salva_interno(chiudi)
        except Exception as e:  # qualunque errore: i passi non si perdono, faccio anche una copia nel backup
            _log.exception("Errore nel salvataggio")
            self.rec = None
            self.in_chiusura = False
            extra = ""
            try:
                copia_in_backup(rec.dir, self._radice(), "errore", int(self.cfg.get("backup_massimo", BACKUP_MASSIMO)))
                extra = " Copia di sicurezza fatta."
            except Exception:
                _log.exception("Anche la copia di sicurezza è fallita")
            if chiudi:
                try:
                    self.root.destroy()
                except Exception:
                    pass
                return
            self.var_nome.set("")
            self._scena_avvio(msg=f"Errore nel salvare. I passi sono in «{rec.dir.name}».{extra}",
                              ok=False)

    def _salva_interno(self, chiudi=False):
        self.in_chiusura = True
        rec = self.rec
        attuale = rec.dir.name
        nuovo = pulisci_nome(self.var_fine.get())
        rec.ferma()
        rec.togli_ripresa_vuota()
        nota = ""
        if nuovo and nuovo != attuale:
            destinazione = unique_path(rec.dir.parent / nuovo)
            try:
                os.rename(rec.dir, destinazione)  # non sovrascrive: ho scelto un nome libero
                rec.dir = destinazione
                rec.titolo = None  # il titolo segue il nuovo nome della cartella
            except OSError as e:
                nota = f" Non rinominato: resta «{attuale}»."
        rec._salva_json()
        rec.scrivi_html()
        index = rec.dir / "index.html"
        n = rec.n_passi
        errori = rec.errori[:]
        self.rec = None
        self.in_chiusura = False
        if chiudi:
            self.root.destroy()
            return
        try:
            os.startfile(index)
        except Exception:
            pass
        msg = f"✓ {n} passo salvato.{nota}" if n == 1 else f"✓ {n} passi salvati.{nota}"
        if errori:
            msg += f" Errori: {len(errori)} (il primo: {errori[0]})."
        self.var_nome.set("")
        self._scena_avvio(msg=msg, ok=not (errori or nota))

    def _errore_tk(self, exc, val, tb):
        import traceback
        _log.error("Errore nell'interfaccia:\n%s", "".join(traceback.format_exception(exc, val, tb)))

    # ---- segnalazioni ----
    def _segnala(self):
        try:
            percorso = crea_report(self.cfg, self.barra_nascosta)
        except Exception as e:
            _log.exception("Impossibile creare il report")
            self._msg(f"Report non creato ({e}). Scrivi a {EMAIL}.", ok=False)
            return
        try:
            subprocess.Popen(f'explorer /select,"{percorso}"')
        except Exception:
            pass
        if not c_e_programma_posta():  # per esempio Windows Server senza Outlook: niente mail da aprire
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(EMAIL)
            except Exception:
                pass
            self._msg(tr("Report creato sul Desktop. Non c'è un programma di posta: mandalo a") + f" {EMAIL} "
                      + tr("(indirizzo copiato)."))
            return
        oggetto = urllib.parse.quote(tr(f"Segnalazione {APP} {VERSION}"))
        corpo = urllib.parse.quote(tr("Cosa stavo facendo e cosa è andato storto:\n\n(allega il file di report)"))
        try:
            webbrowser.open(f"mailto:{EMAIL}?subject={oggetto}&body={corpo}")
        except Exception:
            pass
        self._msg("Report creato sul Desktop: allegalo alla mail che si è aperta.")

    def _chiudi(self):
        if self.rec is not None and not self.in_chiusura:
            if self.scena == "rec":
                self._ferma_e_chiedi()  # la chiusura non butta via niente: porta alla schermata di fine
                return
            if self.scena == "fine":
                self._salva(chiudi=True)
                return
        self.root.destroy()

    def _controlla_richiamo(self):
        """Una seconda copia del programma ci chiede di mostrarci: riportiamo la finestra davanti."""
        try:
            if _EVENTO and ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(_EVENTO), 0) == 0:
                self._porta_in_primo_piano()
        except Exception:
            pass
        try:
            self.root.after(300, self._controlla_richiamo)
        except Exception:
            pass

    def _porta_in_primo_piano(self):
        r = self.root
        try:
            r.deiconify()
            r.lift()
            r.attributes("-topmost", True)
            r.focus_force()
            r.after(400, lambda: r.attributes("-topmost", False))
        except Exception:
            pass

    def run(self):
        self.root.after(300, self._controlla_richiamo)
        self.root.mainloop()


if __name__ == "__main__":
    if _istanza_unica():
        togli_tmp(CONFIG_DIR)
        pulisci_temporanei()
        App().run()
