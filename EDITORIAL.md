# Editorische Regeln

Nach welchen Regeln Text, Satz und Rechtschreibung dieser Ausgabe bearbeitet
sind. Die editorische Notiz am Ende jedes Bandes fasst sie zusammen und nennt
die einzelnen Eingriffe. Wie sich Text und Regeln ändern lassen, beschreibt
[DEVELOPMENT.md](DEVELOPMENT.md#ändern-und-erweitern).

## Textkorrekturen

Berichtigt sind Druckfehler in Schreibung und Satz, außerdem Zahlen, die der
Rechengang an der Stelle selbst als Druckfehler ausweist („100/150 = 66⅓ %“).
Nicht berichtigt ist, wo erst der Gedankengang ein anderes Wort oder Zeichen
verlangt.

In den Tabellen, die das Deutsche Textarchiv (DTA) nicht transkribiert hat, ist
nur berichtigt, was der Rechengang oder die Schreibweise der Tabelle selbst als
Druckfehler ausweist; die editorische Notiz listet diese Stellen auf.

## Satz

- **Silbentrennung:** Ein Trennstrich am Zeilenende bleibt als Bindestrich
  stehen, wenn das Folgewort groß beginnt, eine Konjunktion folgt („Lohn- und
  Preisbewegung“) oder die verbundene Form im Band sonst mit Bindestrich
  vorkommt. Alle anderen Trennungen werden aufgelöst. Die Zählung steht in der
  Ausgabe von `tei2epub.py`.
- **Leerzeichen:** Innerhalb von Abkürzungen (z. B., u. s. w.) und zwischen Zahl
  und £, ℔ oder % stehen schmale geschützte Leerzeichen (U+2009 in `span.nobr`,
  weil manche Reader U+202F nicht kennen), zwischen Zahl und Einheit sowie vor
  Seitenzahlen geschützte Leerzeichen.
- **Auslassungspunkte:** Folgen von drei bis sechs gesperrten Punkten werden
  „…“, mit geschütztem Leerzeichen am vorigen Wort; ein Punkt dicht am Wort
  bleibt als Satzpunkt („ausbieten. … Wir“). Längere Folgen und solche vor einer
  Zahl sind Füllpunkte in Aufstellungen und bleiben, nur ohne Umbruch.
- **Griechisch** steht aufrecht, auch wo der Druck es kursiv setzt.
- **Brüche aus Zahlen bis drei Stellen** stehen schräg in der Zeile wie „⅔“,
  auch wo der Druck sie stapelt (Bd. 3) und das DTA sie als Formel erfasst hat.
  Größere Zahlen („5000/11000“) wären in den kleinen Bruchziffern schwer zu
  lesen und stehen gestapelt, ebenso Brüche mit Variablen („v/C“).
- **Fremdsprachen:** Das DTA markiert keine Sprachen. Englische, französische
  und italienische Zitate und Quellenangaben erkennt der Konverter an ihren
  Funktionswörtern und an einer Wortliste: Ein Wort gilt als fremdsprachig, wenn
  die Mehrzahl der Wörter um es herum auf der Fremdwortliste steht. Die Stellen
  tragen im EPUB `lang`, im PDF gelten ihre Trennmuster (nur diese, ohne die
  französischen Abstände vor Satzzeichen).
- **Formeln** (Bd. 1): Bögen über zusammengehörigen Gliedern wie im Druck statt
  Klammern, die Buchstaben c, v, m mit Klammer über den Beträgen.
- **Tabellen:** Linien stehen nur waagerecht, gestürzte Köpfe des Drucks sind
  waagerecht gesetzt. Läuft ein Eintrag über mehrere Zeilen, steht Text oben,
  alles andere wie im Druck auf seiner letzten Zeile. Tabellen, die für die
  Zeile eines Lesegeräts zu breit sind, sind geteilt. Im PDF ragen zu breite
  Tabellen bis 3 mm in den Bundsteg und sonst nach außen, notfalls verkleinert.
- **Listen mit Führungspunkten** („Dienende Klasse . . . 1,208,648“) stehen
  wie im Druck in Spalten: Bezeichnung, Punkte bis zur Zahl, Zahlen
  rechtsbündig untereinander, Einheit und Summe darunter; Werte, die keine
  bloßen Zahlen sind („3⅝ p. c.“), linksbündig. Im EPUB stehen die Spalten
  ohne Punkte.
- **Seitenverweise** auf denselben Band („Fortzufahren p. 35“) führen als Link
  zu dieser Seite der Erstausgabe, ein Bereich zu seiner ersten Seite. Verweise
  auf andere Bände bleiben ohne Link; Buch I zitieren sie nach späteren
  Auflagen.
- **Maße der PDFs:** Format 5,5 × 8,5 Zoll („Digest“), 11 pt auf 13 pt
  Zeilenabstand, Fußnoten mit sieben Zeilen auf sechs Textzeilen; Satzspiegel
  nach KOMA-Script (`DIV=15`, `BCOR=14mm`, Kolumnentitel im Satzspiegel). Der
  Einzug der Fußnoten richtet sich nach der längsten Nummer des Bandes.

## Heutige Rechtschreibung

Orthographie sowie Getrennt- und Zusammenschreibung folgen den heutigen Regeln.
Lässt der Duden zwei Schreibungen zu, gilt die von ihm empfohlene („von Neuem“,
„bei Weitem“), außer bei Fremdwörtern mit ph („Phantasie“, „Telegraph“,
„Photographie“) und auf -tial/-tiell („Differentialrente“, „potentiell“).

Angeglichen wird die Schreibung, nicht die Sprache: Was man beim Vorlesen hört,
bleibt. Unverändert bleiben deshalb Marx' Wortformen und Satzbau („andren“,
„verschiedne“, „geschehn“), ebenso fremdsprachige Stellen und
frühneuhochdeutsche Zitate (Luther), erkannt an typischen Wortformen innerhalb
von „…“.

Geändert wird:

- **Schreibung der Wörter:** th→t, aa→a, c→k/z, -iren→-ieren, -niss→-nis, Ae→Ä
  usw., ss und ß nach festen Stammregeln (groß, Größe, äußer-, -mäßig, schließen
  …). Masse oder Maße entscheidet der Zusammenhang.
- **Getrennt- und Zusammenschreibung, Wortgruppen:** usw., zugrunde, imstande,
  aufeinander, stattfinden, solange und soweit (als Konjunktion), so viel,
  ebenso wenig, jedes Mal, umso, infolge, sozusagen, aufrechterhalten,
  wiederherstellen, glücklicherweise …
- **Großschreibung** von Substantivierungen: etwas Neues, das Doppelte, im
  Allgemeinen, aufs Höchste.
- **Kleinschreibung** von Pronomen und Zahlwörtern (jeder, alles, andre, viele,
  wenige) außerhalb des Satzanfangs, von Tageszeiten (nachts, morgens) und von
  Adjektiven aus Personennamen (hegelsche, ricardoschen).
- **Kommas** stehen vor Nebensätzen (dass, ob, wenn, weil, wo, worin …), vor
  Infinitivgruppen mit um/ohne … zu, vor „sondern“ und „d. h.“; nicht nach
  Konjunktionen und Partikeln (und dass, ohne dass, je nachdem). Das Komma vor
  einem schließenden Anführungszeichen rückt dahinter, das nach einem Einschub
  zwischen Gedankenstrichen hinter den schließenden Strich.
- **Apostrophe** entfallen in Formen wie ins, aufs, Smiths.
- **Zahlen** haben ein Dezimalkomma und schmale Leerzeichen zwischen den
  Tausendern, ab fünf Stellen, in Tabellen ab vier (50,47 statt 50.47,
  307 068 898 statt 307,068,898, 8894 statt 8,894); im Fließtext auch, wo der
  Druck nicht gliedert (15 000 statt 15000). Ein Komma vor drei Ziffern trennt
  Tausender, jeder andere Punkt oder jedes andere Komma Dezimalen; Ausnahmen
  sind an der MEGA geprüft, die dieselbe Umstellung vornimmt. Uhrzeiten, Maße in
  Fuß und Zoll und Wechselkurse bleiben, wie sie sind. In Listen mit
  Führungspunkten gilt das auch für fremdsprachige Zeilen, damit die Beträge
  einer Spalte gleich aussehen.
