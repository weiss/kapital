# Selbst bauen und erweitern

Aus den TEI-Dateien des Deutschen Textarchivs (DTA) entstehen mit Python die
EPUBs und über LuaLaTeX die PDFs. Zum Bauen genügt der erste Abschnitt; wer Text
oder Code ändern will, liest bis „Ändern und erweitern“, der Rest ist zum
Nachschlagen.

## Bauen

```sh
make            # EPUBs: build/erstausgaben/kapital-{1,2,3}.epub
make check      # EPUBs mit EPUBCheck prüfen, auch Warnungen sind Fehler
make pdf        # PDFs: build/erstausgaben/kapital-{1-1,1-2,2,3-1,3-2}.pdf
make jackets    # nach make pdf: Schutzumschläge, kapital-<teil>-umschlag.pdf
make covers     # Umschlagbilder der EPUBs neu rendern
make clean      # build/ löschen
```

`VARIANT=modern` ergibt die Fassung in heutiger Rechtschreibung, unter
`build/erstausgaben-modern/`; `BANDS=3` baut nur Band 3. Einzelne Dateien
erzeugt auch `python3 tei2epub.py [-v modern] 2 out.epub`.

Voraussetzungen:

- **EPUBs:** Python 3 mit `lxml` (`pip install -r requirements.txt`).
- **`make check`:** [EPUBCheck](https://www.w3.org/publishing/epubcheck/), z. B.
  `pip install epubcheck` (braucht Java). Ein anderer Aufruf geht über
  `EPUBCHECK`, etwa mit dem Debian-Paket:
  `make check EPUBCHECK='java -jar /usr/share/java/epubcheck.jar'`.
- **PDFs und Schutzumschläge:** LuaLaTeX; die Schriften liegen in
  `latex/fonts/`. Unter Debian/Ubuntu (`texlive-xetex` nur für das Paket
  `realscripts`):

  ```sh
  apt install texlive-luatex texlive-latex-recommended texlive-xetex \
      texlive-lang-german texlive-lang-greek texlive-lang-english \
      texlive-lang-french texlive-lang-italian
  ```

- **`make covers`:** Node.js und einmalig
  `cd tools && npm ci && npx playwright install chromium`. Die fertigen Bilder
  sind eingecheckt.

`make pdf` schlägt fehl, wenn einer Schrift eine Glyphe fehlt oder das Log eine
zu breite Zeile (`Overfull \hbox`) oder eine Warnung von LaTeX, Klasse oder
Paket enthält (`tools/check_tex_log.py`). Ausgenommen sind zwei Hinweise von
babel auf `polutonikogreek` und `german`: Beide Namen sind gewollt, sie laden
polytones Griechisch und die Schreibung von 1901.

## Aufbau

Der Konverter `tei2book/` liest die TEI-Dateien eines Bandes, wendet Korrekturen
und gegebenenfalls eine Variante an und wandelt den Text in XHTML um. Aus diesem
Zwischenstand entstehen das EPUB und die LaTeX-Dateien. Was nur für bestimmte
Bände gilt, steht nicht im Konverter, sondern unter `editions/`.

```
tei2epub.py, tei2tex.py  Aufruf: TEI → EPUB bzw. LaTeX
tei2book/                Konverter
  source.py              TEI lesen: Korrekturen, Silbentrennung, Tabellen
  tables.py              abgeschriebene Tabellen: Textnotation → TEI
  words.py               Textblöcke, ihre Wörter, Fremdwörter darunter
  languages.py           englische, französische, italienische Stellen
  book.py                Dateien des Buchs als XHTML (Zwischenstand)
  convert.py             Elemente: TEI → XHTML
  formulas.py            Formeln: TeX-Teilmenge → XHTML
  typography.py          geschützte Leerzeichen, Striche (G′), Umbrüche
  setoff.py              abgesetzte Zeilen erkennen: Rechnungen, Zwischentitel
  notice.py              editorische Notiz
  epub.py                EPUB schreiben: Navigation, Metadaten, ZIP
  latex.py, tabular.py   LaTeX schreiben, Satz der Tabellen darin
  cli.py, dom.py, stamp.py
                         Befehlszeile, XML-Helfer, Version und Datum
kapital.css              Stylesheet aller Bände
latex/praeambel.tex      Präambel der PDFs
latex/fonts/             Crimson Pro (variabel) und Gentium Book, SIL OFL
editions/<edition>/      eine Textgrundlage
  __init__.py            Bände und Teile (VOLUMES): Konfiguration, Texte der
                         Notiz
  sources/               TEI-Dateien + SHA256SUMS
  errata.py              Textkorrekturen (Druckfehler, Erfassungsfehler)
  sperrsatz.py           Erfassungsfehler im Sperrsatz
  tables/<teil>/         abgeschriebene Tabellen (tab-*.txt)
  notes.py               nicht transkribierte Fußnoten aus Tabellen
  words.json             fremde und deutsche Wörter (erzeugt)
  covers/, covers.json   Umschläge der EPUBs und ihre Texte
  jackets.json           Schutzumschläge für den Druck
variants/                optionale Textbearbeitungen (Orthographie)
tools/                   Umschläge, Wortlisten, Prüfungen
experiments/             abgebrochener Pilot: Bd. 1 nach der 4. Auflage aus
  vierte-auflage/        Scan + OCR (siehe dortige README)
```

## Ändern und erweitern

### Text korrigieren

Die Transkriptionen unter `sources/` bleiben unverändert. Korrekturen sind
Ersetzungen im XML-Text, `(alt, neu)`, und stehen in `errata.py`
(Druckfehlerlisten, MEGA-Abgleich, Erfassungsfehler) und `sperrsatz.py`. Der
Suchtext muss genau einmal vorkommen, bei `(alt, neu, n)` genau n-mal; sonst
bricht der Bau ab. Danach die [Wortlisten](#wortlisten) neu erzeugen.

Berichtigt werden Druckfehler in Schreibung und Satz, außerdem Zahlen, die der
Rechengang an der Stelle selbst als Druckfehler ausweist („100/150 = 66⅓ %“).
Nicht berichtigt wird, wo erst der Gedankengang ein anderes Wort oder Zeichen
verlangt.

Zum Nachsehen und Aktualisieren (`<id>` ist der Name der Quelldatei ohne
`.xml`):

- **Faksimiles:**
  `https://www.deutschestextarchiv.de/media/images/<id>/<id>_<NNNN>_1600px.jpg`.
  `<NNNN>` ist die laufende Nummer des Scans aus dem Seitenumbruch
  (`<pb n="22" facs="#f0041"/>`: S. 22 ist Scan `0041`).
- **XML:** `https://www.deutschestextarchiv.de/book/download_xml/<id>`, nur im
  Browser, weil die Seite JavaScript verlangt. Nach einer Aktualisierung
  `SHA256SUMS` erneuern und neu bauen; Korrekturen, die nicht mehr passen,
  brechen den Bau ab.

### Umschläge ändern

- **EPUB:** Texte in `covers.json`, Farben in `jackets.json`. `make covers`
  rendert je Band und Variante ein Bild (`cover1.png`, `cover1-modern.png` …);
  fehlt das einer Variante, nimmt sie das allgemeine.
- **Schutzumschläge** für den Druck bei Lulu (Leinen mit Schutzumschlag): Texte,
  Farben und Motive in `jackets.json`. Größe und Lage eines Motivs sind von Hand
  abgestimmt (`size`, `dx`, `y`, für Bruchstriche `rules`). Die Rückenbreite
  folgt aus der Seitenzahl im LaTeX-Log nach Lulus Tabelle
  (`tools/mk_jacket.py`).

### Code umbauen

Soll eine Änderung am Code die Ausgabe nicht ändern, vergleicht
`tools/compare_builds.py` zwei Stände von `build/`: alle Dateien in den EPUBs,
die `.tex`-Dateien und die Protokolle der Varianten, ohne Version und Datum.

```sh
make clean
make && make VARIANT=modern && make pdf && make pdf VARIANT=modern
mkdir -p work && cp -a build work/baseline   # einmal, vor dem Umbau
python3 tools/compare_builds.py work/baseline build
```

### Weitere Textgrundlage

Etwa die Ausgaben letzter Hand (Bd. 1: 4. Aufl. 1890, Bd. 2: 2. Aufl. 1893,
Bd. 3: 1894): ein Verzeichnis `editions/<name>/` mit eigenem `__init__.py`
(`VOLUMES`), `sources/` und Umschlägen, gebaut mit `make EDITION=<name>`. Jeder
Teil braucht unter `words` eine `WordList`; sie darf anfangs leer sein.

Der Konverter erwartet TEI im DTA-Basisformat. Eine Grundlage, die nicht als TEI
vorliegt (etwa eine OCR), muss zuerst in diese Form gebracht werden.

### Weitere Variante

Ein Modul `variants/<name>.py`, gebaut mit `make VARIANT=<name>`:

```python
# geht in Buch-ID und Ausgabeverzeichnis ein
NAME = 'modern'
# Abschnitt „Rechtschreibung“ der editorischen Notiz
NOTICE = 'Orthographie …'


# TEI-Baum nach Notenzusammenführung und Silbentrennung, vor der Umwandlung in
# XHTML; optional das Protokoll der Änderungen zurückgeben: {(alt, neu): Anzahl}
def transform(root, part):
    ...


# optional: Titel, Beschreibung, 'principle' der Notiz anpassen
def adjust(vol):
    vol['principle'] = '…'
```

## Konfiguration der Bände

`VOLUMES` in `editions/<edition>/__init__.py` beschreibt jeden Band und unter
`parts` seine Teile, einen je TEI-Datei. Die wichtigsten Schlüssel eines Teils:

- **Text:** `raw_fixes` sind die [Korrekturen](#text-korrigieren) im XML-Text.
  `raw_hook` und `struct_hook` sind Funktionen für größere Eingriffe am Text
  bzw. Baum, z. B. falsch verschachtelte Kapitel.
- **Lücken des DTA:** `formulas` und `tables` ersetzen in Dokumentreihenfolge
  die leeren `<formula/>` und `<table>`, siehe [Formeln](#formeln) und
  [Tabellen](#tabellen). `table_notes` enthält Fußnoten, deren Marken in einer
  leeren Tabelle stehen, nach Tabellen-ID (Bd. 1: `notes.py`). `figure` ersetzt
  die leere `<figure/>` durch Zeilen aus beschrifteten Strecken und enthält den
  Satz dazu in der Notiz.
- **Fußnotenzeichen:** `marks_after_stop` stellt sie hinter Satzzeichen und
  schließende Anführungszeichen, wo der Druck sie davor setzt.
- **Seitenzahlen:** `prefix` und `idp` sind Präfixe der Seitenzahlen und
  Seiten-IDs, wenn ein Band aus mehreren Teilen besteht (Bd. 3: `I/`, `II/`).
- **Inhaltsverzeichnis:** Korrekturen in `toc_fixes`, `toc_skip`, `toc_title`.
- **Notiz:** `formula_note` (dazu `formula_note_epub`) und `text_table_note`
  ergänzen sie zu Formeln und Tabellen.

Auf Bandebene:

- **Angaben zum Werk**, für alle Bände gleich: `author`, `original_editor`,
  `series`, `citation`, `transcription`, `facsimile`, `license`, `editor`,
  `publisher` usw.; `original` nennt die Druckvorlage („Erstausgabe“).
- **Erkennung:** `patterns` sind reguläre Ausdrücke für Bücher, Anhänge und
  Zwischenüberschriften der Vorlage, `typography` Zeichen, Einheiten und
  mehrbuchstabige Variable für `tei2book/typography.py`, `upright` Zeichen, die
  der Druck kursiv setzt.
- **Notiz:** `corrections`, `structure` (dazu `structure_epub`,
  `structure_pdf`), `factual_note`, `emphasis_note`, `pages_note` (dazu
  `pages_note_pdf`) und `footnote_note`.
- **Teilung der PDFs:** `print_split` teilt einen Band für den Druck in zwei
  PDFs mit durchlaufender Seitenzählung. `at` nennt die erste Datei des zweiten
  Teils, `move` einen Abschnitt, der ans Ende des ersten vorgezogen wird,
  `front` den Vorspann, den der zweite wiederholt. `pdf_parts` benennt die PDFs
  eines Bandes, der in mehreren erscheint.

### Formeln

Eine Teilmenge von TeX (`\frac`, `_`/`^`, `{A \atop B}`, `\nt{1}{W}` usw.):

- `!` am Anfang setzt die Formel abgesetzt, nachfolgende Satzzeichen wandern
  mit.
- `\braced{^tu _ab _c}{G – W …~ :a | P :ta | …}` setzt Text unter
  übereinandergreifende Klammern: Die erste Angabe nennt die Klammern je Zeile
  über (`^`) und unter (`_`) dem Text, die nächste zuerst; jedes durch `|`
  getrennte Stück nennt nach `:` die Klammern, die es überspannen. Im PDF stehen
  geschweifte Klammern, im EPUB eckige.

### Tabellen

`tables` nennt die IDs. Zu jeder gehört eine Abschrift
`tables/<teil>/tab-<ID>.txt` für EPUB und PDF; fehlt sie, bricht der Bau ab.

```
@ l n n u              Spaltenarten (optional): l links, c mittig, r rechts,
                       t Fließtext (umbricht), n Zahlen, an der Einerstelle
                       ausgerichtet, u Einheit zur Spalte davor, m Beträge
                       wie „1 sh. 6 d.“, an der ersten Zahl ausgerichtet
Bodenart | Rente | <   Zellen; „<“ verbindet mit der Zelle links, „^“ mit
^ | qrs. | £           der Zelle darüber
===                    Ende des Kopfs
:: Erstes Dorf.        Zeile über alle Spalten
A | 1 1/3 | £
B | 25 5/7 {25 2/7} | „
                       berichtigte Angabe, die Lesart des Drucks in Klammern
---                    Linie
Total | 27 | £<note/>  Marke der Fußnote aus `table_notes`
```

- **Zellen** enthalten TEI-Auszeichnung (`<lb/>` für den Umbruch im Kopf);
  `1 1/3` und `2/9` werden Brüche, `80_c` ein Index, `9 317 629` eine Zahl in
  Dreiergruppen. Ohne `@`-Zeile ergeben sich die Spaltenarten aus dem Inhalt.
- **Leerzeile:** Hier beginnt eine weitere Tabelle an derselben Stelle; so sind
  Tabellen geteilt, die für die Zeile eines Lesegeräts zu breit sind.
- **Satz:** Linien und im Druck gestürzte Köpfe stehen waagerecht. Läuft ein
  Eintrag über mehrere Zeilen, steht Text (l, t) oben, alles andere wie im Druck
  auf seiner letzten Zeile.
- **Breite:** Das EPUB wählt die Schriftgröße nach der geschätzten Breite
  (`TABLE_SIZES`, `TABLE_LINE` in `tei2book/convert.py`); der Bau meldet
  Tabellen, die auch im kleinsten Grad zu breit bleiben. Im PDF ragen zu breite
  Tabellen bis 3 mm in den Bundsteg und sonst nach außen, notfalls verkleinert.
- **Berichtigt** ist nur, was der Rechengang oder die Schreibweise der Tabelle
  selbst als Druckfehler ausweist; die Notiz listet diese Stellen auf.

## Satzregeln

Was die editorische Notiz nur zusammenfasst:

- **Silbentrennung:** Ein Trennstrich am Zeilenende bleibt als Bindestrich
  stehen, wenn das Folgewort groß beginnt, eine Konjunktion folgt („Lohn- und
  Preisbewegung“) oder die verbundene Form im Band sonst mit Bindestrich
  vorkommt. Alle anderen Trennungen werden aufgelöst. Die Zählung steht in der
  Ausgabe von `tei2epub.py`.
- **Leerzeichen:** Schmale geschützte stehen innerhalb von Abkürzungen (z. B.,
  u. s. w.) und zwischen Zahl und £, ℔ oder % (U+2009 in `span.nobr`, weil
  manche Reader U+202F nicht kennen), normal breite geschützte zwischen Zahl und
  Einheit und vor Seitenzahlen.
- **Auslassungspunkte:** Folgen von drei bis sechs gesperrten Punkten werden
  „…“, mit geschütztem Leerzeichen am vorigen Wort; ein Punkt dicht am Wort
  bleibt als Satzpunkt („ausbieten. … Wir“). Längere Folgen und solche vor einer
  Zahl sind Füllpunkte in Aufstellungen und bleiben, nur ohne Umbruch.
- **Griechisch** steht aufrecht, auch wo der Druck es kursiv setzt.
- **Fremdsprachen:** Das DTA markiert keine Sprachen. Englische, französische
  und italienische Zitate und Quellenangaben erkennt `tei2book/languages.py` an
  ihren Funktionswörtern und an `words.json`: Ein Wort gilt als fremdsprachig,
  wenn die Mehrzahl der Wörter um es herum auf der Fremdwortliste steht. Die
  Stellen tragen im EPUB `lang`, im PDF gelten ihre Trennmuster (nur diese, ohne
  die französischen Abstände vor Satzzeichen).
- **Formeln** (Bd. 1): Bögen über zusammengehörigen Gliedern wie im Druck statt
  Klammern, die Buchstaben c, v, m mit Klammer über den Beträgen.
- **PDF:** 11 pt auf 13 pt Zeilenabstand, Fußnoten mit sieben Zeilen auf sechs
  Textzeilen; Format 5,5 × 8,5 Zoll („Digest“), Satzspiegel nach KOMA-Script
  (`DIV=15`, `BCOR=14mm`, Kolumnentitel im Satzspiegel). Der Einzug der Fußnoten
  richtet sich nach der längsten Nummer des Bandes.

## Variante `modern`: heutige Rechtschreibung

Orthographie sowie Getrennt- und Zusammenschreibung folgen den heutigen Regeln.
Lässt der Duden zwei Schreibungen zu, gilt die von ihm empfohlene („von Neuem“,
„bei Weitem“), außer bei Fremdwörtern mit ph („Phantasie“, „Telegraph“,
„Photographie“) und auf -tial/-tiell („Differentialrente“, „potentiell“). Marx'
Wortformen und Satzbau bleiben („andren“, „verschiedne“, „geschehn“).

Unverändert bleiben auch fremdsprachige Stellen und frühneuhochdeutsche Zitate
(Luther), erkannt an typischen Wortformen innerhalb von „…“.

Die Änderungen kommen aus Wortlisten, Kontextregeln und Einzelstellen. Der Bau
der EPUBs protokolliert sie in `modern-changes-<teil>.tsv` im
Ausgabeverzeichnis.

### Wortlisten

`variants/modern_map.json` enthält die Umschreibungen einzelner Wörter,
`editions/erstausgaben/words.json` die Wörter, an denen der Konverter in beiden
Fassungen fremdsprachige Stellen erkennt. Beide entstehen zusammen aus allen
Wortformen der drei Bände:

```sh
python3 tools/dump_vocab.py build/vocab.json
python3 tools/mk_modern_map.py build/vocab.json
```

Das braucht `pip install wordfreq spylls` und das deutsche Wörterbuch
`de_DE_frami.dic`/`.aff` aus
[LibreOffice/dictionaries](https://github.com/LibreOffice/dictionaries/tree/master/de)
in `build/`.

Nach Textkorrekturen und nach Änderungen an `variants/modern_overrides.py` beide
Skripte neu laufen lassen. Der Bau erinnert nicht daran: Die Tabelle enthält nur
Wörter, die sich ändern; eine neue Wortform ohne Eintrag bleibt, wie sie ist.

Wie die Umschreibungen entstehen (Regeln wie th→t und -iren→-ieren, Häufigkeit
im heutigen Deutsch, Wörterbuch), beschreibt der Kopf von
`tools/mk_modern_map.py`. Vorrang haben die Einzelentscheidungen und die Muster
für Wortfamilien (Brod, Frohn, allmälig) in `variants/modern_overrides.py`.

### Kontextregeln

In `variants/modern.py`. Sie sehen eine Zeile der Vorlage und, über Zeilen- und
Seitenumbrüche hinweg, die folgende, aber nicht über Auszeichnungen (Sperrung,
Indizes) hinweg.

- **Wörter:** Masse oder Maße (nach „dem“, „im“, „gleichem“ …); Wortgruppen wie
  usw., zugrunde, stattfinden, solange (als Konjunktion), so viel, jedes Mal;
  Apostrophe (ins, aufs, Smiths).
- **Groß** schreiben sie Substantivierungen (etwas Neues, im Allgemeinen, aufs
  Höchste), **klein** Pronomen und Zahlwörter außerhalb des Satzanfangs (jeder,
  alles, andre, viele), Tageszeiten (nachts) und Adjektive aus Personennamen
  (hegelsche).
- **Kommas** stehen vor Nebensätzen (dass, ob, wenn, weil, wo, worin …), vor
  Infinitivgruppen mit um/ohne … zu, vor „sondern“ und „d. h.“; nicht nach
  Konjunktionen und Partikeln (und dass, ohne dass, je nachdem). Das Komma vor
  einem schließenden Anführungszeichen rückt dahinter.
- **Zahlen:** Dezimalkomma; schmale Leerzeichen zwischen den Tausendern ab fünf
  Stellen, in Tabellen ab vier (50,47 statt 50.47, 307 068 898 statt
  307,068,898), im Fließtext auch, wo der Druck nicht gliedert (15 000 statt
  15000). Ein Komma vor drei Ziffern trennt Tausender, jeder andere Punkt oder
  jedes andere Komma Dezimalen; Ausnahmen stehen in `THOUSANDS` und `KEEP`,
  geprüft an der MEGA, die dieselbe Umstellung vornimmt. Uhrzeiten, Maße in Fuß
  und Zoll und Wechselkurse bleiben, wie sie sind.

### Einzelstellen

`variants/modern_spots.py` enthält, was keine Regel trifft, jede Stelle einzeln
geprüft: Schreibungen (`SPELLINGS`) und Kommas (`COMMAS`) als genaue Ersetzungen
und reguläre Ausdrücke für Stellen an einer Auszeichnung (`EDGES`). Ob jede
greift, zeigt das Protokoll.

## Versionen und Releases

GitHub Actions bauen und prüfen bei jedem Push alle EPUBs, PDFs und
Schutzumschläge (`ci.yml`); die Schutzumschläge liegen nur dort, als Artefakt
`umschlaege`. Ein Tag der Form `X.Y.Z` erzeugt ein Release (`release.yml`) mit
den EPUBs als `marx-kapital-<band>-<jahr>[-modern].epub` und den PDFs als
`marx-kapital-<band>[.<teil>]-<jahr>[-modern].pdf`.

Versionen 0.Y.Z sind Vorabfassungen. Ab 1.0.0 zählt Z reine Korrekturen, Y
weitergehende Überarbeitungen; ein neues X steht für eine wesentlich geänderte
Edition.

Die Version kommt aus `git describe --tags --dirty` (oder `VERSION=…`) und steht
mit dem Datum im Impressum der PDFs, unter der editorischen Notiz und in den
EPUB-Metadaten (`schema:version`).

Mit gesetztem `SOURCE_DATE_EPOCH` sind die EPUBs bitgenau reproduzierbar:
Erstelldatum in der Notiz, `dcterms:modified` und Zeitstempel im ZIP. Das
Makefile setzt die Variable in einem Git-Checkout auf die Zeit des letzten
Commits. Die Buch-ID ist eine UUIDv5 aus Edition, Band und Varianten.
