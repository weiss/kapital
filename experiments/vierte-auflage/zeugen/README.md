# Experiment: 4. Auflage mit mehreren Zeugen

Zweiter Versuch nach dem abgebrochenen Pilot (`..`), November 2026. Er klärt,
wie viele Stellen nach einem Abgleich mehrerer unabhängiger Zeugen offen
bleiben und wie verlässlich die automatischen Entscheidungen sind. Stichprobe
wie im Pilot: die Vorworte vor Kap. 1, Kap. 1 und Kap. 8. Der Code ist
Versuchsstand, kein Werkzeug; er nutzt die Module des Piloten (`rec`,
`mewcheck`).

## Zeugen

- **1890, Tesseract und ABBYY** wie im Pilot (Michigan-Scan
  `bub_gb_Tns7AAAAMAAJ`), dazu die Wahl des Piloten je Wort (`rec.choose`).
- **MEGA² II/10** (1991), De-Gruyter-PDF. Der edierte Text ist frei (§ 70
  UrhG), das PDF selbst wird nicht weitergegeben. Es ist ein Scan (300 dpi,
  bitonal) mit einer OCR-Textschicht, kein Satzdaten-PDF.
  - **Struktur, gut brauchbar:** Die Schriftgrößen trennen Text, Noten,
    Verweisziffern und Notennummern; die Seitenzählung von 1890 steht als
    `|n|` im Text; Sperrung des Drucks setzt die MEGA kursiv, und die Kursive
    kommt in der Schicht an.
  - **Text, eine weitere OCR:** Die Wörterbuch-OCR ergänzt Akzente, die der
    Druck nicht hat, modernisiert gelegentlich („Gebrauchswerte“), liest „ck“
    als „kk“ und „l. c.“ als „I.e.“.
  - **Eigene OCR der MEGA-Seiten** (`mega_ocr.py`): Tesseract ohne
    Wörterbuch auf den Seitenbildern, unabhängig von der Wörterbuch-OCR der
    Schicht. Schicht und eigene OCR lesen denselben Druck und zählen beim
    Abstimmen zusammen als eine Stimme.
  - **Die MEGA korrigiert im Text:** Seitenangaben („p. 16“ → „p. 6“), Daten
    („1773“ → „1771“), Namen („Nicolas“ → „Nicholas“), an die Quelle
    angeglichene Zitate. Nach unseren Grundsätzen bleibt dort der Druck.
- **Erstausgabe 1867** aus unserem eigenen EPUB (`make BANDS=1`), also mit
  allen Korrekturen; nur wo sie sich örtlich mit 1890 deckt. Für Kap. 1
  zusätzlich der Anhang „Die Werthform“. Ihre abgeschriebenen Tabellen
  (`editions/erstausgaben/tables/k1/`) decken die Tabellen von Kap. 8 ab.
- **MEW 23** wie im Pilot (OCR von archive.org), nur über normalisierte
  Tokens und als Gegenprobe. Zeno.org ist aus der Arbeitsumgebung nicht
  erreichbar.

## Einrichtung

Arbeitsverzeichnis wie im Pilot (`../work/` oder `$K4WORK`) mit `img/`
(Seitenbilder als `leaf_NNNN.jpg`), `tess/`, `hocr/`, `djvu.xml`,
`mew23.txt` und den Modellen aus `build_models.py`. Dazu:

- das MEGA-PDF als `mega/kapital-1-4.pdf` (oder `$K4MEGA`),
- das EPUB der Erstausgabe: `make BANDS=1` im Repo.

Python-Pakete: wie der Pilot, dazu `pymupdf`, `scipy`, `lxml`, `pillow`.
Tesseract mit `deu`, `fra`, `ita`, `spa`.

## Ablauf

```sh
python3 mega_ocr.py front k1 k8     # Tesseract auf die MEGA-Seiten
python3 pages1890.py front k1 k8    # 1890-Seiten zerlegen, Lesart je Wort
python3 align.py front k1 k8        # abgleichen, entscheiden: result-*.json
python3 evalpunct.py front k1 k8    # Satzzeichen-Detektor messen
python3 checks.py k1                # Fußnoten, Sperrung, MEW-Seiten
python3 tablecheck.py k8            # Tabellen der Erstausgabe prüfen
python3 sample.py SEED              # Stichprobe zum Prüfen am Scan
```

Die Abschnitte (Leaves, MEGA-Seiten, Seitenumbrüche, Tabellen) stehen in
`paths.py`.

## Verfahren

1. **1890-Seiten** (`pages1890.py`): Die Noten beginnen unter der kurzen,
   hellen Linie über ihnen, sonst wie im Pilot über die x-Höhe. Zeilen, die
   nur ABBYY liest, werden ergänzt (Tesseract lässt mit `--psm 4` vereinzelt
   eine ganze Zeile aus).
2. **MEGA-Ströme** (`mega.py`): Text und Noten je Seite relativ zur
   Schriftgröße; der Notenbeginn ist die erste kleine Zeile, ab der bis zum
   Seitenende nur kleine folgen. Zeilenzähler, Kolumnentitel und Seitenzahlen
   fallen weg, Trennungen werden aufgelöst.
3. **Ausrichtung** (`streams.py`): auf Teilwort-Tokens in einer
   Vergleichsform (ß und ſs als ss, eine Form für Anführung und Strich …).
   Weitere Zeugen werden direkt am 1890-Strom ausgerichtet; ihre Lesart einer
   Region ist der Abschnitt zwischen den nächsten Ankern. Blöcke, die eine
   Seite zum Text und die andere zu den Noten rechnet, werden über Kreuz
   gepaart (`align.moved_blocks`).
4. **Entscheidung** (`decide.py`) je Region, in dieser Reihenfolge:
   - **Satzende nach einem Wort:** Verweis (`⁽R⁾`), Anführung und
     Satzzeichen werden abgestimmt; ein Verweis der MEGA bleibt immer
     erhalten. Ferner „l. c.“ in allen Verlesungen und abgetrennte
     Verweisreste.
   - **Brüche** (`frac.py`): Zähler und Nenner im Bild nach ihrer Höhe
     getrennt, jede kleine Ziffer dreifach nebeneinander unter mehreren
     Einstellungen gelesen; Gegenprobe mit 1867. Ausgabe nach DTA: ½ ¼ ¾,
     sonst `\frac{a}{b}`, Prozent als %.
   - **Abstimmung** aus Tesseract, ABBYY, MEGA (eine Stimme) und 1867. Steht
     der Druck (beide Scan-OCRs gleich) gegen MEGA und 1867 zugleich: OCR-Müll
     → MEGA; sauberes Wort → Druck bleibt; sauberes Nicht-Wort →
     Druckfehler-Kandidat.
   - **Ältere Regeln** mit Lexikon, Verwechslungspaaren und MEW. Zahlen, die
     die MEGA anders hat, bleiben wie gedruckt. Akzente entscheidet eine
     Nachlesung des Wortausschnitts mit `fra`, `ita`, `spa`.
   - **Satzzeichen aus dem Bild** (`punct.py`), wo die Lesarten darin
     abweichen: Lage der Glyphen zu Grundlinie und x-Höhe, Komma gegen Punkt
     über das Seitenverhältnis (etwa 1,9 gegen 1,0) und einen hellen
     Kommaschwanz; Verweisziffern und Anführungen gelten als hoch stehend, die
     Verweisklammer ist normal groß.
   - **Glyphen wie im Druck:** Anführungen, Apostrophe und Gedankenstriche
     nach Tesseract (es unterscheidet „ und ‚), wo ABBYY und MEGA nicht
     dagegen sprechen.

## Ergebnisse

„Offen“: Stellen, die keine Regel sicher entscheidet.

| Abschnitt | Seiten | Wörter | Abweichungen | offen | Wort | Satzzeichen | Formel/Bruch | Zahl/Griech./Tabelle |
|---|---|---|---|---|---|---|---|---|
| Vorworte | 23 | 6.859 | 147 | 24 | 15 | 5 | 1 | 3 |
| Kap. 1 | 50 | 18.093 | 434 | 86 | 48 | 16 | 12 | 10 |
| Kap. 8 | 75 | 29.979 | 1.192 | 222 | 87 | 64 | 30 | 41 |

Zum Vergleich: Der Pilot kam auf etwa 370 Stellen für dieselben Seiten, zählte
aber nur Wortunterschiede gegen MEW (Satzzeichen fielen durch die
Normalisierung heraus) und hat seine Fehlerquote nicht gemessen.

- **Übereinstimmung:** Auf 100 Wörter kommen 2 bis 4 Abweichungen zwischen
  den Zeugen (Kap. 8 mit seinen Zahlen und Tabellen am meisten); gut 80 %
  davon entscheiden die Regeln.
- **Automatische Entscheidungen**, gemessen an Stichproben von je 60 am Scan
  (`sample.py`): Wortlaut 1–2 % falsch, Satzzeichen etwa 5–10 %. Jede
  Stichprobe hat die Regeln verbessert; die Fehlerarten stehen unten.
- **Satzzeichen-Detektor** (`evalpunct.py`, Wörter mit übereinstimmenden
  Zeugen): 97 % (Kap. 1), 96 % (Kap. 8), 94 % (Vorworte) richtig. Fast alle
  Fehler sind Enthaltungen; Punkt, Komma, Strichpunkt und Doppelpunkt
  verwechselt er etwa fünfmal auf 2.200 Wörter.
- **Fußnoten:** Die MEGA liefert die Verweise lückenlos (Kap. 1: 1–37 mit
  11a, 17a, 22a) und die Notenanfänge; einzelne Notennummern sind verlesen,
  die Reihenfolge prüft sie. Das Hauptproblem des Pilots ist damit gelöst.
- **Seitenumbrüche 1890:** in der MEGA vollständig (Kap. 1: 1–51).
- **Sperrung:** Die MEGA-Kursive ist der bessere Zeuge. Das Abstandsmodell
  des Piloten markiert kurze Wörter in breit ausgeschlossenen Zeilen und
  übersieht gesperrte Überschriften (Kap. 1: 62 übereinstimmend, 51 nur das
  Modell, 27 nur die MEGA).
- **Silbentrennung:** Kap. 1 hat 459 Trennungen am Zeilenende; bei 416 steht
  das Wort in der MEGA mitten in der Zeile, die MEGA entscheidet also
  Trenn- oder Bindestrich. Bei den übrigen 43 gilt die Regel der
  Erstausgaben.
- **MEW-Seitenzahlen:** Sie stehen in den Kolumnentiteln der MEW-OCR und
  lassen sich vollständig und in der richtigen Reihenfolge platzieren
  (Kap. 1: MEW 50–98).
- **Tabellen:** Die Abschriften der Erstausgabe passen. `tab-208`: 44 von 50
  Feldern bestätigen alle drei Zeugen, abweichend „Mittagsessen“ und „zwei“.
  `tab-271`: offen nur die mehrzeiligen Spaltenköpfe, zwei OCR-Verlesungen
  und „17.2“ gegen wohl „17.9“.
- **Druckfehler-Kandidaten** (Kap. 8: 16, Kap. 1: 2), z. B. „Chesire“,
  „wohse“, „Staatschranke“, „te attract“. Die Liste enthält auch gemeinsame
  OCR-Fehler und Namen, die nicht im Lexikon stehen („Nicolas“ ist so
  gedruckt); sie ist von Hand durchzusehen wie `errata.py`.

## Was noch nicht gelöst ist

- **Gemeinsame Fehler** zweier Zeugen, die beide ein Wörterbuch nutzen
  (ABBYY und die MEGA-Schicht): „rn“ → „m“, „c“ → „e“, Komma statt Punkt.
  Die eigene MEGA-OCR und der Bilddetektor fangen vieles davon ab, nicht
  alles („Eilen“ statt „Ellen“, beide OCRs).
- **Bleistiftspuren** des Vorbesitzers lesen beide Scan-OCRs als Zeichen;
  verworfen wird nur, was die MEGA nicht hat.
- **„!“ und „?“** hält der Bilddetektor für Buchstaben; dort enthält er
  sich.
- **Brüche**, die auch der Bruchleser nicht liest (Kap. 8: rund 30), sowie
  Formeln, Griechisch und die Liniendiagramme am Anfang von Kap. 8: Handsatz
  wie bei den Erstausgaben.
- **Noch nicht gebaut:** TEI, Absätze, Überschriften, Sperrung im Ergebnis,
  Verweisnummern in den Platzhaltern `⁽R⁾`.
