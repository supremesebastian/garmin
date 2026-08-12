# gdash — privates Garmin-Trainingsdashboard

Zieht die Daten direkt aus Garmin Connect, rechnet daraus die Kennzahlen, die
beim Training tatsächlich weiterhelfen, und schreibt daraus **eine einzige
HTML-Datei**, die man im Browser öffnet. Dazu ein Hintergrundjob, der alle zehn
Minuten nachsieht, und ein **MCP-Server**, über den Claude dieselben Zahlen
lesen kann.

Kein Passwort im Projekt, kein manueller Export, kein CDN — die gebaute Datei
funktioniert auch offline.

---

## Was drin ist

**Kopf der Seite**
Countdown bis zum Renntag samt verbleibender Wochen · Garmins Prognosen für
5 km, 10 km, Halbmarathon und Marathon · acht Kacheln mit Mini-Trendlinie:
Fitness, Fatigue, Form, 7-Tage-Volumen, VO₂max, Ruhepuls, HRV, Schlaf.

**Heute**
Die heutige Einheit im Klartext mit Zieltempo, dazu was als Nächstes ansteht ·
die sieben Tage der Woche, farblich markiert als erledigt, teilweise oder
verpasst · automatisch abgeleitete Empfehlungen, nach Dringlichkeit sortiert
und immer mit den Zahlen dahinter („Ein paar Tage zurückschalten — die Fatigue
liegt deutlich vor der Fitness").

**Plan**
Acht Wochen bis zum Wettkampf, in einer einzigen Datei editierbar · die
nächsten zehn Tage · Woche für Woche mit Soll-Ist-Balken · jede geplante
Einheit gegen das gehalten, was tatsächlich in Garmin gelandet ist.

**Fitness**
Fitness gegen Fatigue über zwölf Wochen · Form-Chart: über der Linie frisch,
darunter belastet · Wochenumfang mit Trendlinie.

**Effort**
Jeder Lauf eingestuft als Easy, Moderate oder Hard — nach der Zeit oberhalb
deiner Schwellen-Herzfrequenz · der prozentuale Anteil am Volumen je Stufe,
Woche für Woche (die Antwort auf „sind meine lockeren Tage wirklich locker?") ·
Streudiagramm Tempo gegen Herzfrequenz · Herzfrequenz der lockeren Läufe über
die Zeit · aerobes Decoupling im Long Run: driftet der Puls, während das Tempo
hält?

**Recovery**
HRV gegen deinen persönlichen Normalbereich · Ruhepuls mit
Sieben-Tage-Schnitt · Schlaf aufgeteilt in Tief, Leicht, REM und Wach ·
VO₂max-Verlauf.

**Runs**
Die letzten vier Wochen als Tabelle: Datum, Distanz, Zeit, Tempo,
Durchschnitts- und Maximalpuls, Anteil über der Schwelle, Trainingsbelastung,
Stufe.

**Überall**
Ein Umschalter oben rechts stellt die ganze Seite zwischen Kilometern und
Meilen um — Diagramme, Tabellen und auch die Trainingstexte. Jedes Diagramm
hat einen „Tabelle"-Knopf für die Rohzahlen. Hell und Dunkel sind jeweils
eigens gesetzt, und die Farben sind mit einem Farbenblindheits-Validator
geprüft, nicht nach Gefühl gewählt.

---

## Einrichten

Voraussetzung: Python 3.10 oder neuer und ein Garmin-Connect-Konto.

```bash
git clone https://github.com/supremesebastian/garmin.git
cd garmin
pip install -e .            # oder: pip install garminconnect
```

### 1. Einmal anmelden

```bash
python -m gdash.auth
```

Fragt nach E-Mail, Passwort und gegebenenfalls dem MFA-Code, legt die
OAuth-Tokens in `~/.garminconnect` ab und fasst danach nie wieder ein Passwort
an. Die Tokens halten rund ein halbes Jahr.

> Wer [Taxuspt/garmin_mcp](https://github.com/Taxuspt/garmin_mcp) schon
> eingerichtet hat, kann diesen Schritt überspringen: gdash liest denselben
> Tokenstore. Liegt er woanders, setze `GARMINTOKENS` auf das Verzeichnis.

### 2. Konfigurieren

```bash
cp config.example.toml config.toml
cp plan.example.toml plan.toml
```

In `config.toml` gehören mindestens Renndatum und Schwellen-Herzfrequenz
(Garmin Connect → Benutzereinstellungen → Herzfrequenz). Die Schwelle steuert
die gesamte Effort-Einstufung — wenn eine Zahl stimmen soll, dann diese.

`plan.toml` ist der Trainingsplan. Jede Einheit ist ein `[[session]]`-Block mit
Datum; die Beispieldatei enthält einen kompletten Achtwochenaufbau als
Ausgangspunkt.

### 3. Bauen

```bash
python build_dashboard.py
```

Schreibt `out/dashboard.html`. Der erste Lauf holt 120 Tage Historie und
braucht ein paar Minuten; danach werden nur noch die Lücken nachgezogen.

```bash
python build_dashboard.py --open      # danach gleich im Browser öffnen
python build_dashboard.py --no-sync   # nur aus dem lokalen Cache bauen
python build_dashboard.py --unit mi   # Meilen als Startansicht
python build_dashboard.py --full      # gesamten Zeitraum neu holen
python build_dashboard.py --demo      # mit erfundenen Daten ansehen, ohne Konto
```

`--demo` ist der schnellste Weg, sich das Ergebnis anzusehen: es erzeugt einen
plausiblen Zwölf-Wochen-Aufbau und schreibt `out/demo.html`, ganz ohne Garmin.

### 4. Automatisch aktuell halten

```bash
python watch_garmin.py
```

Fragt alle zehn Minuten nach der jüngsten Aktivität — eine billige Anfrage —
und baut nur dann komplett neu, wenn eine neue Aktivität aufgetaucht ist.
Zusätzlich läuft alle sechs Stunden ein Pflichtdurchgang, weil Schlaf, HRV und
Ruhepuls erst am Morgen danach in Garmin ankommen.

Als Dienst unter Linux, `~/.config/systemd/user/gdash.service`:

```ini
[Unit]
Description=gdash — Garmin-Dashboard aktuell halten

[Service]
WorkingDirectory=%h/garmin
ExecStart=%h/garmin/.venv/bin/python watch_garmin.py
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
systemctl --user enable --now gdash
```

Unter macOS tut es ein `launchd`-Plist mit `StartInterval` oder schlicht ein
Cron-Eintrag auf `python build_dashboard.py --quiet`.

---

## Der MCP-Server

Der Server von Taxuspt liefert Garmin roh — über hundert Tools für alles, was
die API hergibt. Dieser hier liefert die andere Hälfte: das, was das Dashboard
zeigt, also die bereits ausgerechneten Größen. Beide lassen sich parallel
betreiben und ergänzen sich.

```bash
python serve_mcp.py                     # stdio
python serve_mcp.py --transport http    # http://127.0.0.1:8765/mcp
```

### Tools

| Tool | Antwortet auf |
|---|---|
| `dashboard_summary` | Countdown, die acht Kennzahlen, die dringendsten Empfehlungen |
| `training_load` | Fitness, Fatigue und Form als Tagesreihe |
| `recommendations` | alle Empfehlungen, gerankt, mit den zugrunde liegenden Zahlen |
| `weekly_volume` | Wochenumfang samt Trend |
| `effort_distribution` | Easy/Moderate/Hard-Verteilung des Volumens |
| `recovery_metrics` | HRV, Ruhepuls, Schlafphasen, VO₂max |
| `recent_runs` | die letzten Läufe mit Tempo, Puls, Effort-Anteil, Belastung |
| `long_run_decoupling` | aerobes Decoupling der langen Läufe |
| `plan_status` | Erfüllungsgrad, nächste zehn Tage, Woche für Woche |
| `todays_session` | was heute ansteht und was davon schon gelaufen ist |
| `race_readiness` | Countdown, Prognosen, aktueller Formstand |
| `refresh_data` | frische Daten von Garmin holen |
| `rebuild_dashboard` | die HTML-Datei neu schreiben |

Distanzen kommen in der Einheit, nach der gefragt wird — die meisten Tools
nehmen `unit: "km"` oder `unit: "mi"`.

### An Claude anschließen

**Claude Desktop** — `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "gdash": {
      "command": "python",
      "args": ["/pfad/zu/garmin/serve_mcp.py"],
      "env": { "GDASH_CONFIG": "/pfad/zu/garmin/config.toml" }
    }
  }
}
```

**Claude Code:**

```bash
claude mcp add gdash -- python /pfad/zu/garmin/serve_mcp.py
```

Dann lassen sich Fragen stellen wie „Wie sieht meine Form vor dem Marathon
aus?", „Sind meine lockeren Läufe wirklich locker?", „Liege ich hinter dem
Plan?" oder „Was soll ich diese Woche ändern?".

---

## Wie gerechnet wird

**Fitness, Fatigue, Form.** Exponentiell gewichtete Mittel der täglichen
Trainingsbelastung: Fitness über 42 Tage, Fatigue über 7. Form ist der Stand
von gestern, also Fitness minus Fatigue vor der heutigen Einheit. Als
Belastung zählt Garmins eigener Wert; fehlt er, wird Banister-TRIMP aus Dauer
und Durchschnittspuls gerechnet, und ganz ohne Puls bleibt die Dauer als grober
Stellvertreter. Die Zeitkonstanten stehen in `config.toml`.

**Effort-Einstufung.** Nicht nach Tempo, sondern nach der Zeit oberhalb deiner
Schwellen-Herzfrequenz. Unter 5 % gilt ein Lauf als Easy, über 25 % als Hard,
dazwischen als Moderate — beides einstellbar. Genau deshalb landet ein
Bergaufdauerlauf richtig einsortiert und ein schneller Kilometer am Ende eines
lockeren Laufs kippt die Einstufung nicht.

**Aerobes Decoupling.** Für jeden Lauf ab 70 Minuten wird der Verlauf in zwei
Hälften geteilt und das Verhältnis von Geschwindigkeit zu Herzfrequenz
verglichen. Positive Werte heißen: der Puls steigt, während das Tempo hält.
Unter 5 % gilt die Grundlagenausdauer für diese Distanz als tragfähig.

**Empfehlungen.** Etwa ein Dutzend Regeln auf Form, Steigerungsrate,
Easy-Anteil, HRV gegen Baseline, Ruhepuls gegen Monatsmittel, Schlafschuld,
Decoupling, VO₂max-Richtung, Planerfüllung, Long-Run-Lücke und Taper. Jede
liefert Schweregrad und die Zahlen, aus denen sie entstanden ist; sortiert wird
nach Dringlichkeit. Statusfarben stehen nie allein — es gibt immer Symbol und
Wort dazu.

---

## Aufbau

```
build_dashboard.py     Das eine Skript: holen, rechnen, HTML schreiben
watch_garmin.py        Der Hintergrundjob
serve_mcp.py           Der MCP-Server
config.example.toml    Konfiguration zum Kopieren
plan.example.toml      Achtwochenplan zum Kopieren

src/gdash/
  garmin_client.py     Anmeldung über die gecachten Tokens
  collect.py           Alles, was mit dem Netz spricht
  cache.py             Lokaler JSON-Cache unter data/
  metrics.py           Belastungskurve, Effort, Decoupling, Wochenvolumen
  plan.py              Plan lesen und gegen die Realität halten
  advice.py            Die Empfehlungsregeln
  snapshot.py          Ein Datenpaket für Browser und MCP
  render.py            Schreibt die HTML-Datei
  units.py             Einheiten und Formulierungen für die Python-Seite
  demo.py              Erfundene Daten für Vorschau und Tests
  assets/              Stylesheet und die eigene SVG-Chart-Engine
```

Nur `collect.py` und `garmin_client.py` reden mit Garmin. Alles andere liest
aus dem Cache — deshalb laufen Metriken, Rendering und Tests ohne Netz und ohne
Konto.

---

## Tests

```bash
pip install -e ".[dev]"
pytest
```

122 Tests über Belastungsrechnung, Effort-Einstufung, Decoupling, Plan-Abgleich,
Empfehlungsregeln, Einheitenumrechnung und einen End-to-End-Build, der prüft,
dass die erzeugte Datei wirklich nichts nachlädt.

---

## Datenschutz

Alles bleibt lokal. Die Tokens liegen in `~/.garminconnect`, der Datencache in
`data/`, das Ergebnis in `out/`. `config.toml`, `plan.toml`, `data/` und `out/`
sind über `.gitignore` ausgeschlossen — es landet nichts Persönliches
versehentlich im Repository. Die gebaute HTML-Datei enthält deine Trainingsdaten
im Klartext; wenn du sie teilst, teilst du sie mit.

## Lizenz

MIT.
