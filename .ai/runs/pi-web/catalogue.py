"""The tool library's categories and products, for make_data.py.  Name, German name, description, German description.
A category's first six products are spread over the branches; the further ones of three categories are the items of the prepared bookings."""
# id, name, German name, longest loan in days, check after return, qualification, lowest and highest value in euros
CATEGORIES = [
    ('power', 'Power tools', 'Elektrowerkzeuge', 7, True, None, 80, 420), ('garden', 'Garden', 'Garten', 7, True, None, 60, 560),
    ('ladders', 'Ladders', 'Leitern', 5, False, None, 70, 480), ('camping', 'Camping', 'Camping', 21, True, None, 40, 390),
    ('events', 'Events', 'Veranstaltungen', 5, False, None, 60, 600), ('measuring', 'Measuring', 'Messgeräte', 10, False, None, 40, 580),
    ('kitchen', 'Kitchen', 'Küche', 7, False, None, 45, 320), ('transport', 'Transport', 'Transport', 5, False, None, 50, 450),
    ('cleaning', 'Cleaning', 'Reinigung', 7, True, None, 70, 520), ('sewing', 'Textiles', 'Textilien', 14, True, None, 50, 430),
    ('wood', 'Woodworking', 'Holzbearbeitung', 7, True, None, 40, 540), ('bike', 'Bicycles', 'Fahrräder', 14, True, None, 60, 590),
    ('water', 'Water sports', 'Wassersport', 10, True, 'water', 180, 600), ('heavy', 'Heavy equipment', 'Schwergeräte', 3, True, 'heavy', 300, 600),
    ('electronics', 'Electronics', 'Elektronik', 14, False, None, 30, 350)]
PRODUCTS = {
'power': '''Cordless drill 18 V|Akku-Bohrschrauber 18 V|Two batteries, charger and a box of screwdriver bits.|Zwei Akkus, Ladegerät und ein Kasten mit Bits.
Rotary hammer SDS-plus|Bohrhammer SDS-plus|For concrete up to 26 mm; bring your own drill bits.|Für Beton bis 26 mm; Bohrer bitte selbst mitbringen.
Circular saw 190 mm|Handkreissäge 190 mm|Comes with a guide rail of 1.4 m and a new blade.|Mit Führungsschiene von 1,4 m und einem neuen Sägeblatt.
Random orbital sander|Exzenterschleifer|Connects to any vacuum with a 35 mm hose; discs are sold at the counter.|Passt an jeden Sauger mit 35-mm-Schlauch; Schleifscheiben gibt es an der Theke.
Angle grinder 125 mm|Winkelschleifer 125 mm|With face shield. Cutting discs are not included.|Mit Gesichtsschutz. Trennscheiben sind nicht dabei.
Tile cutter with water tray|Fliesenschneider mit Wasserwanne|Cuts porcelain up to 60 cm long; empty the tray before you return it.|Schneidet Feinsteinzeug bis 60 cm; Wanne bitte vor der Rückgabe leeren.''',
'garden': '''Hedge trimmer 55 cm|Heckenschere 55 cm|Electric, with 25 m of extension cable.|Elektrisch, mit 25 m Verlängerungskabel.
Lawn aerator|Vertikutierer|Working width 32 cm. Mow short before you use it.|Arbeitsbreite 32 cm. Rasen vorher kurz mähen.
Garden shredder|Gartenhäcksler|Takes branches up to 40 mm; ear protection is in the bag.|Für Äste bis 40 mm; der Gehörschutz liegt in der Tasche.
Seed and salt spreader|Streuwagen für Saat und Salz|Holds 20 litres; the opening has twelve settings.|Fasst 20 Liter; die Öffnung hat zwölf Stufen.
Tiller, petrol|Motorhacke, Benzin|Runs on unleaded petrol. Return it with a clean set of blades.|Läuft mit Normalbenzin. Bitte mit sauberen Hackmessern zurückgeben.
Telescopic pruning saw|Teleskop-Astsäge|Reaches five metres from the ground, no ladder needed.|Reicht vom Boden aus fünf Meter hoch, ganz ohne Leiter.''',
'ladders': '''Step ladder, 6 rungs|Stehleiter, 6 Stufen|Working height 3.3 m, folds flat behind a car seat.|Arbeitshöhe 3,3 m, passt zusammengeklappt hinter den Autositz.
Extension ladder, 2 x 12|Schiebeleiter, 2 x 12|Reaches a gutter at 6.5 m. Two people should carry it.|Reicht bis zur Dachrinne in 6,5 m. Bitte zu zweit tragen.
Platform ladder with rail|Podestleiter mit Geländer|A safe place to stand for painting ceilings.|Sicherer Stand beim Streichen von Decken.
Folding ladder, 4 x 4|Gelenkleiter, 4 x 4|Works as a ladder, a trestle or a low platform.|Als Leiter, Bock oder niedrige Bühne zu benutzen.
Telescopic ladder 3.8 m|Teleskopleiter 3,8 m|Only 80 cm long when closed; pull every step until it clicks.|Geschlossen nur 80 cm lang; jede Sprosse bis zum Klicken ausziehen.
Roof ladder with hooks|Dachleiter mit Haken|For pitched roofs between 25 and 50 degrees.|Für Dächer mit 25 bis 50 Grad Neigung.
Step ladder, 4 rungs|Stehleiter, 4 Stufen|Light enough for one hand, with a tray for paint.|Mit einer Hand zu tragen, mit Ablage für Farbe.
Step ladder, 8 rungs|Stehleiter, 8 Stufen|For stairwells and high shelves; rubber feet.|Für Treppenhäuser und hohe Regale; mit Gummifüßen.
Leaning ladder, 14 rungs|Anlegeleiter, 14 Sprossen|With a crossbar against slipping.|Mit Quertraverse gegen das Wegrutschen.
Fruit picking ladder|Obstbaumleiter|Three legs, so it stands on uneven meadows.|Drei Beine, steht auch auf unebener Wiese.
Library ladder, wood|Bücherleiter, Holz|Two hooks hold it on a rail or on a shelf.|Zwei Haken halten sie an Schiene oder Regal.
Trestle pair with plank|Bockpaar mit Bohle|Carries 200 kg in the middle of the plank.|Trägt 200 kg in der Mitte der Bohle.''',
'camping': '''Family tent, 5 people|Familienzelt, 5 Personen|Two bedrooms; allow half an hour for the first time.|Zwei Schlafkabinen; beim ersten Mal eine halbe Stunde einplanen.
Trekking tent, 2 people|Trekkingzelt, 2 Personen|Weighs 2.1 kg and stands without pegs.|Wiegt 2,1 kg und steht auch ohne Heringe.
Sleeping mats, set of 4|Isomatten, 4 Stück|Self-inflating, 5 cm thick, with a repair kit.|Selbstaufblasend, 5 cm dick, mit Flickzeug.
Camping stove, two burners|Campingkocher, zwei Flammen|Uses screw cartridges. Never use it inside a tent.|Für Schraubkartuschen. Niemals im Zelt benutzen.
Cool box with compressor|Kompressor-Kühlbox|Runs on 12 V or mains and freezes down to -18 degrees.|Läuft mit 12 V oder Netzstrom und kühlt bis -18 Grad.
Rucksack 65 litres|Rucksack 65 Liter|The back length can be adjusted; the rain cover is in the lid.|Rückenlänge verstellbar; die Regenhülle steckt im Deckel.''',
'events': '''Projector, full HD|Beamer, Full HD|HDMI cable and remote control are in the case.|HDMI-Kabel und Fernbedienung liegen im Koffer.
Screen with tripod, 2 m|Leinwand mit Stativ, 2 m|Set up by one person in three minutes.|Allein in drei Minuten aufgestellt.
Folding tables, set of 3|Klapptische, 3 Stück|Each seats six; they fit into an estate car.|Je sechs Plätze; passen in einen Kombi.
Active speakers, pair|Aktivlautsprecher, Paar|For rooms of up to 80 people, with stands.|Für Räume bis 80 Personen, mit Stativen.
Pop-up gazebo 3 x 3 m|Faltpavillon 3 x 3 m|Take the weights with you even when there is no wind.|Gewichte auch bei Windstille mitnehmen.
Party lights, 20 m|Lichterkette, 20 m|Weatherproof, forty warm white bulbs, four spare ones.|Wetterfest, vierzig warmweiße Lampen, vier Ersatzlampen.
Wireless microphone set|Funkmikrofon-Set|Two microphones and a receiver; batteries are charged.|Zwei Mikrofone und ein Empfänger; Akkus sind geladen.
Beer benches, 5 sets|Bierzeltgarnituren, 5 Stück|Forty seats. You need a trailer or a van.|Vierzig Plätze. Anhänger oder Transporter nötig.
Popcorn machine|Popcornmaschine|Makes a litre a minute; measuring cup included.|Schafft einen Liter pro Minute; Messbecher liegt bei.
Dishes for 50 people|Geschirr für 50 Personen|Plates, cups and cutlery in four boxes; return them washed.|Teller, Tassen und Besteck in vier Kisten; bitte gespült zurück.
Stage platforms, 4 pieces|Bühnenpodeste, 4 Stück|Two square metres each, at 20 or 40 cm height.|Je zwei Quadratmeter, 20 oder 40 cm hoch.
Coffee machine, 80 cups|Kaffeemaschine, 80 Tassen|Needs 40 minutes to heat. Descaled every month.|Braucht 40 Minuten zum Heizen. Wird monatlich entkalkt.''',
'measuring': '''Cross line laser|Kreuzlinienlaser|Levels itself; visible for 20 m indoors.|Nivelliert sich selbst; im Raum 20 m weit sichtbar.
Laser distance meter 50 m|Laser-Entfernungsmesser 50 m|Also adds up areas and volumes.|Rechnet auch Flächen und Volumen aus.
Thermal camera|Wärmebildkamera|Shows cold bridges best when it is below 5 degrees outside.|Zeigt Wärmebrücken am besten unter 5 Grad Außentemperatur.
Moisture meter for walls|Feuchtemessgerät für Wände|With a table for plaster, wood and concrete.|Mit einer Tabelle für Putz, Holz und Beton.
Electricity meter plug|Strommessgerät für die Steckdose|Records a week of consumption of one appliance.|Zeichnet den Verbrauch eines Geräts eine Woche lang auf.
Sound level meter|Schallpegelmesser|Class 2, with a windscreen and a small tripod.|Klasse 2, mit Windschutz und kleinem Stativ.''',
'kitchen': '''Fruit press, 12 litres|Obstpresse, 12 Liter|For apples you have to chop first.|Äpfel müssen vorher zerkleinert werden.
Food dehydrator, 6 trays|Dörrautomat, 6 Etagen|Mushrooms take about eight hours at 45 degrees.|Pilze brauchen etwa acht Stunden bei 45 Grad.
Stand mixer 5 litres|Küchenmaschine 5 Liter|Dough hook, whisk and a mincer attachment.|Knethaken, Schneebesen und Fleischwolf-Aufsatz.
Pasta machine|Nudelmaschine|Seven thicknesses and two cutters. Never wash it.|Sieben Stärken und zwei Schneidwalzen. Nicht abwaschen.
Preserving pot, automatic|Einkochautomat|Holds fourteen one-litre jars; also keeps punch hot.|Für vierzehn Litergläser; hält auch Punsch warm.
Raclette for 8 people|Raclette für 8 Personen|With a stone plate for vegetables.|Mit einer Steinplatte für Gemüse.''',
'transport': '''Hand truck, 200 kg|Sackkarre, 200 kg|Pneumatic tyres, also good on gravel.|Luftreifen, auch auf Kies gut zu fahren.
Roof box 420 litres|Dachbox 420 Liter|Only with roof bars; the key is on the tag.|Nur mit Dachträgern; der Schlüssel hängt am Etikett.
Moving boxes, 25 pieces|Umzugskartons, 25 Stück|Folded in a bag; fold them again before you return them.|Gefaltet im Sack; bitte wieder gefaltet zurückgeben.
Furniture dollies, pair|Möbelroller, Paar|Carry a washing machine across a flat floor.|Tragen eine Waschmaschine über ebenen Boden.
Bicycle carrier for 3|Fahrradträger für 3|For a tow bar; check the lights before you drive.|Für die Anhängerkupplung; vor der Fahrt das Licht prüfen.
Stair climbing trolley|Treppensteiger-Karre|Three wheels on each side take the steps.|Je drei Räder pro Seite nehmen die Stufen.
Roof bars, universal|Dachträger, universal|For cars with rails; carries 75 kg.|Für Autos mit Reling; trägt 75 kg.
Lashing straps, 8 pieces|Spanngurte, 8 Stück|Five metres each, with ratchets.|Je fünf Meter, mit Ratschen.
Folding handcart|Faltbarer Bollerwagen|Carries two children or 70 kg of shopping.|Für zwei Kinder oder 70 kg Einkäufe.
Carrying straps for two|Tragegurte für zwei|For heavy furniture; the instructions are sewn in.|Für schwere Möbel; die Anleitung ist eingenäht.
Pallet truck|Hubwagen|Lifts 2,000 kg on level ground.|Hebt 2.000 kg auf ebenem Boden.
Moving blankets, 12 pieces|Umzugsdecken, 12 Stück|Washed after every loan.|Werden nach jeder Ausleihe gewaschen.''',
'cleaning': '''Carpet cleaner|Teppichreiniger|Cleaning liquid for 30 square metres is included.|Reinigungsmittel für 30 Quadratmeter liegt bei.
Steam cleaner|Dampfreiniger|Only for sealed floors; let it cool down before refilling.|Nur für versiegelte Böden; vor dem Nachfüllen abkühlen lassen.
Pressure washer 140 bar|Hochdruckreiniger 140 bar|With surface cleaner and 10 m of hose.|Mit Flächenreiniger und 10 m Schlauch.
Construction vacuum|Bausauger|Takes water as well as dust; filter class M.|Saugt Wasser und Staub; Filterklasse M.
Window cleaning robot|Fensterputzroboter|Stays on the glass for 20 minutes without power.|Hält ohne Strom noch 20 Minuten an der Scheibe.
Dehumidifier 20 litres a day|Bautrockner 20 Liter am Tag|Runs all night; the tank stops it when it is full.|Läuft die ganze Nacht; schaltet bei vollem Tank ab.''',
'sewing': '''Sewing machine|Nähmaschine|Twenty-three stitches; needles for jeans are in the drawer.|Dreiundzwanzig Stiche; Jeansnadeln liegen im Fach.
Overlock machine|Overlockmaschine|Already threaded: tie the new thread to the old one.|Ist eingefädelt: neuen Faden an den alten knoten.
Embroidery machine|Stickmaschine|Reads patterns from a USB stick.|Liest Muster vom USB-Stick.
Steam iron station|Dampfbügelstation|Use tap water, not distilled water.|Leitungswasser verwenden, kein destilliertes.
Eyelet and snap press|Ösen- und Druckknopfpresse|With dies for 8, 10 and 12 mm.|Mit Einsätzen für 8, 10 und 12 mm.
Dressmaker's dummy|Schneiderpuppe|Adjustable from size 36 to 44.|Verstellbar von Größe 36 bis 44.''',
'wood': '''Clamp set, 8 pieces|Schraubzwingen, 8 Stück|Four of 30 cm and four of 80 cm.|Vier mit 30 cm und vier mit 80 cm.
Chisel set, 6 pieces|Stechbeitel, 6 Stück|Sharpened after every loan, so mind your fingers.|Nach jeder Ausleihe geschärft: Vorsicht, Finger.
Folding workbench|Klappbare Werkbank|Clamps boards up to 60 cm wide.|Spannt Bretter bis 60 cm Breite.
Router with 12 bits|Oberfräse mit 12 Fräsern|Eight millimetre collet, with a circle guide.|Spannzange 8 mm, mit Zirkel für Kreise.
Biscuit joiner|Flachdübelfräse|A bag of 50 biscuits is included.|Ein Beutel mit 50 Flachdübeln liegt bei.
Planer thicknesser|Abricht- und Dickenhobel|Weighs 28 kg. Check the wood for nails first.|Wiegt 28 kg. Holz vorher auf Nägel prüfen.''',
'bike': '''City bicycle, 7 gears|Stadtrad, 7 Gänge|Frame of 53 cm, two locks and a basket.|Rahmen 53 cm, zwei Schlösser und ein Korb.
Child trailer for 2|Kinderanhänger für 2|Fits every common axle; helmets are lent with it.|Passt an jede übliche Achse; Helme gibt es dazu.
Cargo trailer, 60 kg|Lastenanhänger, 60 kg|With a tarpaulin and a flag.|Mit Plane und Wimpel.
Repair stand|Montageständer|Clamps the seat post, not the frame.|An der Sattelstütze einspannen, nicht am Rahmen.
Bicycle travel case|Fahrradkoffer|Take off the pedals and the front wheel.|Pedale und Vorderrad vorher abbauen.
Bicycle tool case|Fahrrad-Werkzeugkoffer|With a chain gauge and a puller for cranks.|Mit Kettenlehre und Kurbelabzieher.''',
'water': '''Canoe for 3 people|Kanu für 3 Personen|Three paddles, a dry barrel and a roof pad.|Drei Paddel, eine Packtonne und eine Dachauflage.
Touring kayak|Tourenkajak|For lakes and calm rivers, 4.6 m long.|Für Seen und ruhige Flüsse, 4,6 m lang.
Inflatable kayak for 2|Luftkajak für 2|Dry it for a day before you return it.|Vor der Rückgabe einen Tag trocknen lassen.
Paddle board|Stand-up-Paddleboard|Pump, leash and paddle are in the rucksack.|Pumpe, Leine und Paddel sind im Rucksack.
Life jackets, 4 sizes|Schwimmwesten, 4 Größen|Try them on at the counter.|Bitte an der Theke anprobieren.
Rowing boat with trailer|Ruderboot mit Trailer|You need a tow bar and a place to launch it.|Anhängerkupplung und Slipstelle erforderlich.''',
'heavy': '''Plate compactor 90 kg|Rüttelplatte 90 kg|Two people have to load it.|Zum Verladen sind zwei Personen nötig.
Log splitter, 7 tonnes|Holzspalter, 7 Tonnen|Logs up to 55 cm; both hands stay on the levers.|Für Holz bis 55 cm; beide Hände bleiben an den Hebeln.
Concrete mixer 140 litres|Betonmischer 140 Liter|Rinse the drum at once after use.|Trommel sofort nach dem Benutzen ausspülen.
Demolition hammer 16 kg|Abbruchhammer 16 kg|With a pointed and a flat chisel.|Mit Spitz- und Flachmeißel.
Floor sanding machine|Parkettschleifmaschine|Edge sander included; paper is charged by the sheet.|Mit Randschleifer; Schleifpapier wird einzeln berechnet.
Trench roller|Grabenwalze|Remote control with a 10 m cable.|Fernbedienung mit 10 m Kabel.''',
'electronics': '''Soldering station|Lötstation|From 150 to 450 degrees, with six tips.|Von 150 bis 450 Grad, mit sechs Spitzen.
Multimeter|Multimeter|Up to 600 V. Check the test leads first.|Bis 600 V. Vorher die Messleitungen prüfen.
Phone repair kit|Handy-Reparaturset|Suction cup, spudgers and 48 bits.|Saugnapf, Hebel und 48 Bits.
Oscilloscope, 2 channels|Oszilloskop, 2 Kanäle|Up to 50 MHz, with two probes.|Bis 50 MHz, mit zwei Tastköpfen.
Label printer|Etikettendrucker|One roll of tape is included.|Eine Rolle Band liegt bei.
Film and slide scanner|Film- und Diascanner|Scans about 60 slides an hour.|Scannt etwa 60 Dias pro Stunde.'''}
PRODUCTS = {c: [tuple(line.split('|')) for line in text.splitlines()] for c, text in PRODUCTS.items()}
assert all(len(p) == 4 for rows in PRODUCTS.values() for p in rows) and all(len(rows) >= 6 for rows in PRODUCTS.values())
