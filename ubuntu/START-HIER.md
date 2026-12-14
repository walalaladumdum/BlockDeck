## Neu: Paper-Plugins und Besucherstatistiken

Bei Paper ersetzt Plugins die Mods-Seite. Suche auf Modrinth und CurseForge mit erforderlichen Plattform-Abhaengigkeiten. Installation im plugins-Ordner bei gestopptem Server. CurseForge verwendet den vorhandenen API-Schluessel.

Besucher werden aus alten und neuen Minecraft-Spielerdaten, frueheren Welten und gespeichertem Besucherverlauf erkannt. Spielzeit, Tode, Mob- und Spielerkills stammen aus gespeicherten Weltstatistiken und koennen beim Spielen verzoegert sein. Fehlende Werte bleiben unbekannt. Zeiten verschiedener Welten werden nicht addiert.

Paket vollstaendig entpacken, `sudo bash update.sh` ausfuehren und die Website mit Strg+F5 neu laden. Laufende Minecraft-Container werden dabei nicht gestoppt.

# BlockDeck direkt auf deinem Ubuntu-Mini-PC

## Aktuell: Spielports nach Startreihenfolge

Beim Start vergibt BlockDeck den ersten freien, von laufenden Docker-Containern noch nicht veröffentlichten Port ab 25565. Gestoppte Profile reservieren keinen Spielport. Der erste gestartete Server erhält normalerweise 25565, der zweite 25566, der dritte 25567. Freie Lücken werden wiederverwendet. Bereits laufende Server werden niemals umnummeriert. Stoppt 25565, bleibt ein laufender Server auf 25566; der nächste Start kann wieder 25565 erhalten. Ein Neustart eines laufenden Containers behält seinen Port. Nach Stoppen und erneutem Starten kann sich der Port ändern.

Unter Profile und in der Übersicht wird der aktuelle Spielport für laufende Server angezeigt. Minecraft verbindet sich mit Mini-PC-Adresse:PORT. Andere Dienste außerhalb von Docker können einen Port ebenfalls belegen; dann meldet Docker beim Start einen Portkonflikt, ohne den fremden Dienst zu stoppen. Zusätzliche Spielports müssen weiterhin durch deine Firewall- bzw. Tailscale-Regeln erreichbar sein. Das Update lässt laufende Container und ihre bisherigen Ports unverändert; die neue Vergabe greift beim nächsten Start eines gestoppten Servers. Frühere Hinweise zu festen Profilports sind damit überholt.

## Neu: Profile und mehrere gleichzeitige Server

Aktuelles Paket vollständig entpacken und bei deiner vorhandenen Installation einmal `sudo bash update.sh` ausführen. Website neu laden und wieder anmelden. Der Update-Vorgang stoppt keine Minecraft-Server. Beim ersten Anmelden mit der neuen Website wird das bisherige aktive Profil samt Einstellungen, Port 25565 und vorhandenem Container blockdeck-minecraft übernommen. Welten werden nicht verschoben.

Oben im Dashboard oder unter Profile zwischen gespeicherten Profilen wählen. Das wählt nur aus, welchen Server Übersicht, Konsole, Mods und Einstellungen bedienen. Andere Profile werden dabei nicht gestoppt. Die Auswahl gilt für den Verwaltungsdienst; wenn ein anderer Tab das aktive Profil wechselt, werden veraltete schreibende Anfragen mit einer Meldung abgewiesen.

Deine vorhandene Fabric-Instanz: Unter Profile → + Neue Instanz den vorhandenen Ordnernamen unter /data/minecraft eintragen. Existiert der Ordner bereits, fragt BlockDeck nach Import oder neuer Instanz in einem anderen Ordner. Beim Import werden gespeicherte Einstellungen und Manifestangaben übernommen; bei unbekannten Versionen die Formularangaben vorher prüfen. Ein bereits registrierter Ordner wählt sein bestehendes Profil aus. Es werden keine Welten oder Mods verschoben. Alternativ bleibt der Sammelimport unter Vorhandene Instanzen hinzufügen verfügbar. Alle anderen Serverprozesse dieser Instanz müssen für einen neuen Import gestoppt sein.

Zum Parallelbetrieb Profil A auswählen und unter Übersicht starten. Danach Profil B auswählen und starten. Zum Stoppen oder Lesen der Konsole wieder das jeweilige Profil wählen. Minecraft verbindet sich mit Mini-PC-Adresse:PORT, beispielsweise mini-pc:25565 und mini-pc:25566. Für zusätzliche Ports müssen die vorhandenen Firewall- und Tailscale-Zugriffsregeln das Spielen erlauben; das Update öffnet keine Firewall oder Routerfreigaben. Tailscale Serve auf 8787 betrifft weiter ausschließlich die Verwaltungswebsite, nicht die Minecraft-Spielports.

Jedes Profil erhält einen eigenen Container, Einstellungen und Port. Modpacks aus der integrierten Suche werden ab diesem Update automatisch als eigene Profile gespeichert. Wird eine bereits gespeicherte Pack-Version erneut gewählt, wird deren Profil wieder ausgewählt. Vor dem Start einer schon laufenden Pack-Version muss diese zuerst gestoppt werden; es wird kein zweiter Prozess für dasselbe Profil erstellt. Ältere Installationen, die vor diesem Update nicht mehr das aktive Profil waren, werden nicht automatisch rekonstruiert; vorhandene Instanzordner können ausdrücklich als Profile aufgenommen werden.

BlockDeck reserviert zusätzlich zum Java-RAM 2 GB je Container. Das Gesamtbudget für BlockDeck-Container ist der tatsächlich erkannte RAM abzüglich 1 GiB für Ubuntu ohne Desktop; bei exakt 16 GiB sind das 15 GiB. Der Wert wird abgerundet, damit die Reserve eingehalten wird. Beispiel: zwei Profile mit jeweils 4 GB Java-RAM reservieren zusammen 12 GB. Ein Profil mit 6 GB Java-RAM und eines mit 4 GB reservieren zusammen 14 GB und können bei mindestens 15 GiB erkanntem RAM gemeinsam starten. Größere Packs besser einzeln betreiben. Der Container-Start prüft die tatsächlichen Speicherlimits anderer laufender oder gerade neu startender BlockDeck-Profile. Das ist eine Kapazitätsprüfung, keine Zusage zur Leistung beliebiger Modpacks oder zusätzlicher Anwendungen.

Zwei laufende Profile dürfen nicht denselben Weltordner verwenden. Separate Btrfs-Subvolumes oder Snapshots mit unterschiedlichen Pfaden sind möglich. Andere, außerhalb von BlockDeck gestartete Minecraft-Prozesse werden nicht automatisch beendet oder in die Profilverwaltung importiert.

Die Profilverwaltung liegt geschützt unter /opt/blockdeck/profiles.json. Einstellungen und Modpack-Auswahl des ausgewählten Profils werden für ältere Werkzeuge zusätzlich in die bisherigen Dateien gespiegelt. Instanzzuordnungen und Ausschlussdateien bleiben berücksichtigt. Gestoppte Profile lassen sich unter Profile löschen. Der zugehörige gestoppte Container wird entfernt; Instanzordner, Welten, Mods, Konfigurationen und Snapshots bleiben erhalten. Das letzte Profil bleibt bestehen. Neue doppelte Profile für denselben Instanzordner werden verhindert.

Die Website läuft zusammen mit der Serververwaltung auf deinem Mini-PC. Eine Veröffentlichung bei Sites ist nicht erforderlich. Deine vorhandenen Welten, Pack-Auswahl, Instanzzuordnungen und Verbindungsschlüssel werden beim Update beibehalten. Der Minecraft-Server wird durch dieses Update weder gestoppt noch gestartet; nur der Verwaltungsdienst wird neu gestartet.

## Deine bestehende Installation aktualisieren

1. Das vollständige Paket auf den Mini-PC kopieren und entpacken. Die Ordner web/ und alle Skripte müssen zusammen bleiben.
2. Ein Terminal im entpackten Ordner öffnen.
3. Ausführen:

       sudo bash update.sh

4. Das Update zeigt die Website-Adresse an, wenn der Mini-PC bereits bei Tailscale angemeldet ist. Sie sieht etwa so aus: https://mini-pc.DEIN-NETZ.ts.net
5. Falls Tailscale Serve noch nicht auf Port 8787 zeigt, ausführen:

       sudo tailscale serve --bg 8787

6. Die angezeigte HTTPS-Adresse im Browser öffnen. Diese Adresse ist KEIN localhost-Link und funktioniert auf Geräten in deinem privaten Tailscale-Netz.
7. Unter Verbindung nur deinen bisherigen BlockDeck-Verbindungsschlüssel eingeben. Die Serveradresse wird automatisch eingetragen. Falls nötig, den Schlüssel auf dem Mini-PC anzeigen:

       sudo cat /opt/blockdeck/token

Den Schlüssel nur in deiner Website eingeben, niemals im Chat teilen. Er bleibt nur im Arbeitsspeicher des Tabs; nach einem Neuladen erneut anmelden.

## Wenn keine Tailscale-Adresse erkannt wurde

Auf dem Mini-PC mit `tailscale status` prüfen, dass Tailscale angemeldet ist. Falls noch nicht eingerichtet, die offizielle Anleitung verwenden: https://tailscale.com/download/linux

Anschließend ausführen:

    sudo python3 /opt/blockdeck/configure-web.py
    sudo tailscale serve --bg 8787

configure-web.py registriert ausschließlich die von Tailscale gemeldete private HTTPS-Adresse. Ein Dienstneustart ist danach nicht nötig. Falls Tailscale um Aktivierung von HTTPS bittet, dem angezeigten Link folgen. `tailscale funnel` wird nicht benötigt.

Auf jedem Gerät, das die Website öffnen soll, muss Tailscale aktiv und dasselbe private Netz zugänglich sein. Der Mini-PC muss eingeschaltet bleiben. Die alte Windows-Vorschau auf Port 4174 wird nicht mehr benötigt.

## Direkt am Mini-PC öffnen

Im Browser auf dem Mini-PC funktioniert auch:

    http://127.0.0.1:8787

Diese Loopback-Adresse funktioniert ausschließlich auf dem Mini-PC selbst. Der Dienst bindet weiter nur an 127.0.0.1; der Verwaltungsport wird nicht offen ins Heimnetz oder Internet gestellt. Für andere Geräte ist die private Tailscale-HTTPS-Adresse vorgesehen. Auch lokal bleibt der Verbindungsschlüssel erforderlich.

## Daten und Dienste

- Website-Dateien: /opt/blockdeck/web
- Verwaltungsdienst: /opt/blockdeck/agent.py, systemd-Dienst blockdeck
- Schlüssel: /opt/blockdeck/token
- Minecraft-Instanzen: bestehende Auswahl, einschließlich /data/minecraft mit Btrfs-Subvolumes
- Modrinth und CurseForge: vorhandene Anbindung bleibt erhalten. Für Suche und Downloads braucht der Mini-PC Internet; CurseForge nutzt weiterhin deinen dort gespeicherten API-Schlüssel.

Die Website-Dateien und die Verwaltungs-API kommen vom selben Dienst. Ausgeliefert werden ausschließlich index.html, app.js und style.css sowie eine öffentliche Versionskennung ohne Geheimnisse. API-Aufrufe benötigen weiterhin den Schlüssel. Die Origin-Prüfung akzeptiert die registrierte Tailscale-Adresse sowie die bestehenden lokalen Vorschau-Adressen. Der Dienst läuft weiter mit den bisherigen Docker-Rechten; es wurde keine Anmeldung oder Tailscale-Zugriffskontrolle entfernt.

## Neuinstallation auf einem anderen Mini-PC

Nur wenn dort noch KEIN BlockDeck installiert ist: `sudo bash install.sh`. Die Installation fragt nach der Minecraft-EULA, legt einen neuen Verbindungsschlüssel an und startet noch keinen Minecraft-Server. Bei deiner vorhandenen Installation ausschließlich update.sh verwenden.

## Fehlerhilfe

    sudo systemctl status blockdeck
    sudo journalctl -u blockdeck -n 80
    tailscale serve status

Wenn die Website erscheint, aber Origin nicht erlaubt meldet, `sudo python3 /opt/blockdeck/configure-web.py` ausführen und die dort ausgegebene HTTPS-Adresse verwenden. Wenn auf dem Mini-PC keine Website unter 127.0.0.1:8787 erscheint, das gesamte Paket erneut entpacken und update.sh ausführen; danach den Dienststatus prüfen. Bei Fehlermeldungen keine Schlüssel oder Passwörter weitergeben.

## Einstellungen im Instanzordner

Unter Einstellungen speichert der normale Speichern-Knopf zusätzlich die Datei blockdeck-instance.json direkt im aktiven Instanzordner, zum Beispiel /data/minecraft/claws-of-berk/blockdeck-instance.json. Sie enthält Minecraft-Version, Modloader, Java-RAM und die Spieleinstellungen. Verbindungsschlüssel, Containerkennung und Ports bleiben außerhalb dieser portablen Datei. Die Datei gehört dem Eigentümer des Instanzordners und lässt sich ohne sudo bearbeiten, sofern du Schreibrechte auf die Instanz hast.

Mit „Aus Instanzordner laden“ werden diese Einstellungen ins ausgewählte Profil übernommen. Dafür den Server stoppen. Die Änderung wirkt beim nächsten Start. Beim Wechsel zu einem gestoppten Profil oder beim Zuordnen eines anderen Instanzordners wird die Datei automatisch geladen. Fehlt sie, bleiben die Profileinstellungen erhalten. Ungültige Dateien oder nicht zum Modpack passende Versionen verhindern den Wechsel. Bei laufenden Profilen bleiben die Einstellungen unverändert; zum erneuten Einlesen zuerst stoppen und das Profil erneut auswählen. Beim Import über + Neue Instanz werden vorhandene Einstellungen und Manifestdaten automatisch übernommen; der Dialog zeigt erkannte Version und Loader vor der Auswahl an. Alte Instanzen ohne Datei müssen einmal über Einstellungen gespeichert werden.

Die Datei liegt im Btrfs-Subvolume und wird mit dessen Snapshot gesichert. Nach einer Wiederherstellung das gestoppte Profil erneut auswählen oder „Aus Instanzordner laden“ wählen, damit die zentrale Profilverwaltung wieder denselben Stand erhält. Bei verwalteten Modpacks müssen Version und Loader zu dem ausgewählten Pack passen; die Datei installiert oder wechselt kein anderes Modpack. Keine automatische Erkennung aus beliebigen Fabric-/Forge-Dateien.


## Ordnername und automatische Erkennung

Beim Ordnerladen und bei jeder Ordnerauswahl wird der Profilname aus dem Ordnernamen vorbelegt; er lässt sich vor dem Speichern bearbeiten. Zuerst hat eine vorhandene blockdeck-instance.json Vorrang. Andernfalls liest BlockDeck run.sh, start.sh, server.sh, fabric-server-launcher.properties sowie passende Dateinamen und die Forge-Bibliotheksverzeichnisse. Erkannt werden eindeutige Minecraft-Versionen und Loader, etwa Forge aus libraries/net/minecraftforge/forge/1.18.2-40.x und Fabric aus fabric-server-mc.1.20.1-loader....jar. Skripte werden niemals ausgeführt. Allgemeine server.jar-Dateien, Shellvariablen und widersprüchliche Installationsreste können nicht zuverlässig ausgewertet werden; dann Version und Loader selbst auswählen. RAM kommt aus blockdeck-instance.json oder bleibt beim Formularwert. Die Erkennung allein startet keinen Server.

Zum Aufräumen mehrfach angelegter Profile zuerst das zu entfernende Profil stoppen, dann unter Profile auf Profil löschen klicken und bestätigen. Anhand von Ordnerpfad und Spielport prüfen, welchen Eintrag du behalten möchtest. Bei Löschung des ausgewählten Profils wird ein verbleibendes Profil ausgewählt. Andere Server laufen weiter.

## Alle Instanzen gesammelt hinzufügen

Unter Profile auf „Alle Instanzen automatisch hinzufügen“ klicken. BlockDeck prüft alle direkten, sichtbaren Ordner und Btrfs-Subvolumes unter /data/minecraft. Symbolische Verknüpfungen werden ausgelassen. Bereits zugeordnete Ordner werden übersprungen; erneutes Klicken erzeugt keine Duplikate. Der Sammelimport verändert keine Dateien in den Instanzordnern und startet keine Container. Das ausgewählte Profil und laufende Server bleiben erhalten.

Die Namen entsprechen den Ordnernamen. Einstellungen aus blockdeck-instance.json haben Vorrang; sonst greift die Erkennung aus den Startdateien. Ist Version oder Loader nicht eindeutig, erscheint der Ordner mit „Angaben nötig“ im Ergebnisbericht und kann über das vorhandene Formular ergänzt werden. Bei fehlender RAM-Angabe werden zunächst 4 GB Java-RAM angesetzt. Vor dem ersten Start Einstellungen prüfen und andere Serverprozesse derselben Instanz stoppen. Spielports werden automatisch getrennt vergeben. Es gelten weiterhin maximal 30 Profile; weitere Ordner werden mit dem Grund im Ergebnisbericht aufgeführt. Der Import wird ausdrücklich per Knopfdruck ausgelöst, damit gelöschte Profile nicht bei jedem Seitenaufruf wieder angelegt werden.

## Genaue Loader-Versionen und Paper

Zusätzlich zu Minecraft-Version und Loader-Typ kann blockdeck-instance.json nun loader_version enthalten, zum Beispiel 40.2.21 für Forge oder 0.15.11 für Fabric. Alte Dateien ohne dieses Feld bleiben gültig. BlockDeck erkennt die genaue Version aus passenden Forge-/Fabric-Startdateien, JAR-Namen und Bibliotheksverzeichnissen. Bei mehreren widersprüchlichen Versionsständen wird keine genaue Version geraten. Im Profilformular und unter Einstellungen steht das Feld „Genaue Modloader-Version“ zur Kontrolle oder manuellen Eingabe bereit. Beim Start vorhandener eigener Forge-/Fabric-Profile wird eine fehlende eindeutige Loader-Version automatisch ergänzt und in Profil und Instanzdatei gespeichert. Bereits eingetragene Versionen werden beibehalten.

Eigene Forge-Server erhalten FORGE_VERSION, Fabric-Server FABRIC_LOADER_VERSION. Bei leerem Feld gilt der Standard des Container-Installers. Modrinth- und CurseForge-Packs bestimmen ihre Loader-Version weiterhin durch ihr Pack; eine abweichende manuelle Vorgabe wird nicht an den Pack-Installer übergeben. Paper ist jetzt als eigener Servertyp auswählbar. Bestehende Vanilla-Profile werden nicht automatisch geändert. Zum Wechsel bei gestopptem Server unter Einstellungen Paper auswählen und speichern; vorher einen Snapshot der Instanz anlegen. Paper unterstützt keine Forge-/Fabric-Mods und kann das Vanilla-Spielverhalten verändern. Plugins werden in dieser Version nicht über die Mods-Seite verwaltet. Das Loader-Versionsfeld pinnt bei Paper keinen Paper-Build.

Technische Referenzen: https://docker-minecraft-server.readthedocs.io/en/latest/types-and-platforms/server-types/forge/ und https://docker-minecraft-server.readthedocs.io/en/latest/types-and-platforms/server-types/fabric/ sowie https://docker-minecraft-server.readthedocs.io/en/latest/types-and-platforms/server-types/paper/

## Interner Port bleibt bei der Instanz

BlockDeck liest vor jedem Start server-port aus der server.properties des gewählten Instanzordners. Dieser Wert wird für die interne Seite der Docker-Zuordnung und als SERVER_PORT für den Container verwendet. Beispiel: server-port=24444 und erster freier externer Port 25565 ergeben -p 25565:24444. BlockDeck schreibt die server.properties dabei nicht selbst um und ersetzt den vorhandenen Port nicht durch den externen Port. Der Container bekommt denselben internen Port übergeben, damit Installer und Gesundheitsprüfung dazu passen. Andere Einstellungen wie MOTD oder Schwierigkeit werden weiterhin wie bisher vom Container angewendet.

Fehlen Datei oder server-port, gilt intern der Minecraft-Standard 25565. Ungültige Portwerte führen vor dem Containerstart zu einer Fehlermeldung. Symbolische Verknüpfungen werden abgewiesen. Laufende Container ändern sich durch das Update nicht; die neue Zuordnung greift nach Stoppen und erneutem Starten. Bereits durch ältere Versionen geänderte Portwerte werden nicht automatisch rekonstruiert. Wenn gewünscht, bei gestopptem Server den eigenen internen Port wieder in server.properties eintragen.

## Aktueller CPU- und RAM-Verbrauch, MOTD erhalten

Die Übersicht fragt etwa alle acht Sekunden docker stats für den ausgewählten Container ab. CPU wird in Prozent angezeigt (100 % entspricht einem voll genutzten CPU-Kern, mehrere Kerne können mehr als 100 % ergeben). RAM zeigt den tatsächlichen Containerverbrauch und das Containerlimit; das ist nicht die Java-Heap-Auslastung und nicht der Gesamtverbrauch von Ubuntu. Das separat konfigurierte Java-RAM steht unter dem Messwert. Bei nicht verfügbaren Messwerten erscheint ein Hinweis statt geschätzter Werte. Gestoppte Server zeigen 0. Die Anzeige benötigt dieses Dienst-Update auf dem Mini-PC.

Existiert server.properties, übergibt BlockDeck keine MOTD-Variable mehr an den Container. Die dort gespeicherte MOTD einschließlich Farbcodes und Zeilenumbrüchen bleibt erhalten. Der Servername im Einstellungsformular dient nur noch als Standard-MOTD beim ersten Anlegen einer Instanz ohne server.properties. Andere Spieleinstellungen werden weiterhin wie bisher angewendet. Bereits früher überschriebene MOTDs werden nicht automatisch wiederhergestellt. Neue Container nach Stoppen und Starten verwenden die Änderung; bloßes docker restart übernimmt geänderte Container-Umgebungsvariablen nicht.

Referenz zum Erhalt nicht gesetzter Eigenschaften: https://docker-minecraft-server.readthedocs.io/en/latest/configuration/server-properties/

## Profile umbenennen und vorsichtigere Forge-Erkennung

Profilkarten zeigen bei gestoppten Servern keinen Port-Hinweis mehr. Über „Umbenennen“ kann der Anzeigename eines beliebigen Profils geändert werden, auch wenn es läuft. Ordnername, MOTD, Portzuordnung und Welten bleiben unverändert.

Die Forge-Erkennung ignoriert auskommentierte Zeilen und reine Installer-JARs. Für Forge muss eine passende Server-JAR oder eine vorhandene unix_args.txt im passenden Forge-Bibliotheksverzeichnis vorhanden sein. Ein leerer Versionsordner oder ein Verweis auf nicht installierte Dateien reicht nicht mehr aus. NeoForge-Dateinamen werden nicht mehr als Forge-Dateinamen erkannt. Mehrdeutige Installationsreste ergeben weiterhin keine eindeutige Auswahl. Bereits gespeicherte Angaben in blockdeck-instance.json bleiben maßgeblich. Wenn dort früher ein falscher Loader gespeichert wurde, den Server stoppen, unter Einstellungen den richtigen Loader und die passende Loader-Version auswählen und speichern. Das korrigiert auch die Instanzdatei.

## Bestehende Profile neu erkennen und Icons

Auf jeder Profilkarte gibt es „Version & Loader neu erkennen“. Das Profil muss gestoppt sein. Die Erkennung ignoriert blockdeck-instance.json und bisherige Profilangaben und untersucht erneut die vorhandenen Startdateien und Installationsartefakte. Das Ergebnis wird zur Bestätigung angezeigt. Erst danach werden Minecraft-Version, Loader und gegebenenfalls genaue Loader-Version im betreffenden Profil und in blockdeck-instance.json ersetzt. Profilname, RAM und vorhandene MOTD bleiben unverändert. Bei fehlender oder widersprüchlicher Erkennung wird nichts geändert. Bei verwalteten Modpacks dürfen erkannte Version und Loader nicht den Vorgaben des Packs widersprechen. Nicht erkannte Vanilla-/Paper-Installationen benötigen weiterhin eine manuelle Auswahl.

Profilkarten zeigen die server-icon.png aus dem jeweiligen Instanzordner, wenn der Server oder das Modpack eine gültige PNG-Datei mit 64 × 64 Pixeln bereitstellt. Ohne passendes Icon bleibt das Blocksymbol. Über „Icon ersetzen“ PNG, JPEG oder WebP wählen. Das Bild wird mittig quadratisch zugeschnitten und auf 64 × 64 Pixel umgerechnet; die bisherige server-icon.png wird ersetzt. Die Datei liegt damit auch im Btrfs-Snapshot der Instanz. Minecraft lädt das neue Icon nach dem nächsten Serverstart. Der Upload kann auch während des Betriebs erfolgen, ohne den Server neu zu starten. Für selbst ersetzte Icons setzt BlockDeck die Schutzoptionen gegen erneutes Überschreiben durch den Container bzw. Modpack-Overrides. Namensänderungen und Welten sind davon unabhängig.

## Icon und Name direkt bearbeiten

Auf das Icon einer Profilkarte klicken, um es zu ersetzen. Auch das Blocksymbol ohne eigenes Icon ist anklickbar. Beim Darüberfahren wird ein Stift eingeblendet. Neben dem Profilnamen erscheint beim Darüberfahren ebenfalls ein Stift; dieser öffnet das Umbenennen. Beide Bedienelemente sind per Tab erreichbar und beschriftet. Auf Touch-Geräten ist der Stift neben dem Namen dauerhaft sichtbar. Die separaten Knöpfe „Icon ersetzen“ und „Umbenennen“ entfallen.

## Neue Instanz mit eigenem Btrfs-Subvolume

Unter Profile auf „+ Neue Instanz“ klicken. Profilname, Minecraft-Version, Servertyp, RAM und optional die genaue Loader-Version wählen. Der Ordnername wird aus dem Profilnamen vorgeschlagen und kann angepasst werden. „Instanz erstellen“ legt ein echtes Subvolume mit btrfs subvolume create unter /data/minecraft/ORDNER an, speichert blockdeck-instance.json darin und fügt ein neues Profil hinzu. Bestehende Ordner werden nicht übernommen oder überschrieben. Der bisher ausgewählte Server bleibt ausgewählt; die neue Profilkarte anklicken und bei Bedarf starten. Erst beim Start werden die Serverdateien heruntergeladen, eine Welt erzeugt und der externe Spielport vergeben. Die Erstellung allein startet nichts und erstellt noch keinen Snapshot.

/data muss eingehängt und /data/minecraft ein vorhandener Ordner auf Btrfs sein. BlockDeck erzeugt hier keinen normalen Ersatzordner auf ext4. Die Werkzeuge btrfs und findmnt müssen vorhanden sein. Fehlen sie bei einer alten Installation, auf Ubuntu einmal sudo apt install btrfs-progs util-linux ausführen; neue Installationen enthalten diese Abhängigkeiten. Das Subvolume erbt die Eigentümer-IDs von /data/minecraft. Bei einem root-eigenen Elternordner verwendet BlockDeck wie der bisherige Containerstandard UID/GID 1000. Die Konfigurationsdatei erhält den Eigentümer der Instanz und kann entsprechend ohne sudo bearbeitet werden. Bei abweichenden Benutzer-IDs sollten die Besitzrechte passend gesetzt werden.

Der Verwaltungsdienst muss Schreibrechte auf /data/minecraft haben; das bestehende Update richtet dies über systemd ein. Falls ein Fehler erst nach dem Anlegen des Subvolumes auftritt, bleibt es erhalten und die Meldung nennt den Pfad. BlockDeck löscht keine Daten zum Aufräumen. Den Ordner dann prüfen und gegebenenfalls als vorhandene Instanz aufnehmen. Das Löschen eines Profils entfernt weiterhin kein Btrfs-Subvolume.

## Modpacks automatisch in Btrfs-Subvolumes installieren

Neue Installationen aus Modrinth und CurseForge erhalten automatisch ein eigenes Btrfs-Subvolume unter /data/minecraft sowie ein Profil. Der Ordnername besteht aus dem Packnamen, der Quelle und einer kurzen eindeutigen Kennung für Projekt und Pack-Version. So können gleichnamige Packs und verschiedene Versionen getrennt existieren. Minecraft-Version und Loader des Packs werden in blockdeck-instance.json gespeichert. Die genaue Loader-Version verwaltet weiterhin der Pack-Installer. Nach dem Anlegen wird das neue Profil ausgewählt und die Installation wie bisher über den Serverstart ausgeführt. Bei zu wenig RAM bleibt das neue Profil gespeichert und kann nach Anpassen des RAM oder Stoppen eines anderen Servers gestartet werden.

Ein bereits gespeichertes Profil derselben Pack-Version wird wiederverwendet. Bereits zugeordnete externe Instanzen und bestehende ältere Packverzeichnisse unter /opt/blockdeck/packs werden beibehalten; sie werden nicht automatisch verschoben. Nur neue Packinstallationen bekommen automatisch ein Subvolume. Ein zufällig bereits vorhandener, nicht zugeordneter Zielordner wird nicht überschrieben; BlockDeck zeigt stattdessen eine Meldung. Fehlt die eingehängte Btrfs-Partition oder fehlen die Werkzeuge, wird die neue Installation angehalten, statt auf das Root-Dateisystem auszuweichen. Ein automatisch angelegtes Profil wird nicht wieder gelöscht, falls der anschließende Minecraft-Start fehlschlägt. Vorhandene Welten bleiben erhalten.

## Btrfs-Snapshots über die Website

Auf der Profilkarte auf „Snapshots“ klicken. Das Fenster listet passende Stände aus /data/snapshots auf. „Snapshot erstellen“ erzeugt einen schreibgeschützten Btrfs-Snapshot mit dem Namen INSTANZORDNER_TTMM_HHMMSS; bei einer Namenskollision wird eine kurze Kennung angehängt. Zum Erstellen und Wiederherstellen muss der Server gestoppt sein. BlockDeck prüft zusätzlich, ob ein anderer laufender Docker-Container auf den Instanzordner zugreift. Andere außerhalb von Docker laufende Serverprozesse derselben Instanz musst du selbst stoppen.

„Wiederherstellen“ setzt nach Bestätigung die gesamte Instanz einschließlich Welt, Mods, Einstellungen und Icon zurück. Vorher wird der aktuelle Stand als schreibgeschützter Snapshot mit dem Zusatz _vor-wiederherstellung gesichert. Der gewählte Snapshot bleibt unverändert; für die aktive Instanz wird eine neue beschreibbare Kopie erstellt. Der Server bleibt gestoppt. Einstellungen aus einer vorhandenen blockdeck-instance.json werden anschließend in die zentrale Profilverwaltung übernommen. Der Profilname bleibt unverändert. Bei Packprofilen dürfen Minecraft-Version und Loader nicht der konfigurierten Pack-Version widersprechen. Alte Snapshots ohne Instanzdatei lassen die bisherigen Profileinstellungen bestehen; diese vor dem Start passend prüfen.

Der Austausch erfolgt über temporäre Subvolumes im Instanzverzeichnis, damit die systemd-Schreibfreigaben und getrennte Mounts nicht zu einem Verschieben über Dateisystemgrenzen führen. Bei einem fehlgeschlagenen Austausch versucht BlockDeck, den bisherigen Instanzpfad wiederherzustellen. Zur zusätzlichen Absicherung bleiben vorherige Instanz-Subvolumes unter versteckten Namen .blockdeck-before-restore-* erhalten. Sie werden von der normalen Instanzliste ignoriert. Bei Fehlern können außerdem .blockdeck-restore-* übrigbleiben; die Fehlermeldung nennt die Pfade. Diese Reste werden nicht automatisch gelöscht. Alle Sicherungsstände sind auf derselben Btrfs-Partition und ersetzen keine Kopie auf einem anderen Datenträger.

Voraussetzungen: Instanz direkt unter /data/minecraft als Subvolume, /data eingehängt, /data/snapshots als Ordner direkt unter /data, beide Ziele auf demselben Btrfs-Dateisystem und btrfs-progs/util-linux installiert. install.sh und update.sh legen /data/snapshots nur bei eingehängtem Btrfs-/data neu an und erweitern die Schreibfreigabe des Verwaltungsdienstes. Bestehende Rechte des Snapshot-Ordners werden nicht geändert. Verschachtelte Subvolumes in einer Instanz werden abgewiesen, weil Btrfs-Snapshots sie nicht rekursiv mit sichern.

Vorhandene Snapshots mit dem Prefix des Instanzordners oder des aktuellen Profilnamens und _TTMM_Uhrzeit werden ebenfalls angezeigt. Neue Snapshots verwenden immer den stabilen Instanzordnernamen, damit sie nach Umbenennen des Profils weiter sichtbar bleiben. Bei alten Snapshots mit einem früheren Anzeigenamen den Namen außerhalb von BlockDeck entsprechend zuordnen. Es gibt keine automatische Snapshot-Löschung oder Aufbewahrungsregel.

Btrfs-Referenz: https://btrfs.readthedocs.io/en/latest/btrfs-subvolume.html

## Snapshots löschen und Aufbewahrung einstellen

Im Snapshot-Fenster hat jeder Stand einen Knopf „Löschen“. Die endgültige Löschung muss bestätigt werden; die aktive Instanz bleibt unverändert. Der Server muss gestoppt sein. BlockDeck akzeptiert nur eindeutig diesem Profil zugeordnete direkte Snapshot-Pfade unter /data/snapshots, prüft das Btrfs-Subvolume und verwendet ausschließlich btrfs subvolume delete. Symbolische Links, fremde Pfade, aktive Docker-Zugriffe und verschachtelte Subvolumes werden abgewiesen. Manuell kann auch eine Sicherung vor einer Wiederherstellung ausdrücklich gelöscht werden.

Unter „Automatische Aufbewahrung“ Aus, neueste 5, 10, 20 oder 50 wählen. Standard ist Aus. „Übernehmen & bereinigen“ zeigt vor der Aktivierung die aktuell zu löschenden Stände und fragt nach Bestätigung. Danach gilt die Regel pro Profil: ältere reguläre Snapshots werden beim Erstellen eines neuen Snapshots automatisch bereinigt. Die Regel wird zentral beim Profil gespeichert, sodass eine Wiederherstellung von Instanzdateien sie nicht verändert. Es gibt keinen Hintergrund-Zeitplan; extern angelegte Snapshots werden beim nächsten Durchlauf mit berücksichtigt.

Die Reihenfolge beruht auf dem tatsächlichen Btrfs-Erstellungsdatum, nicht auf dem jahrfreien Dateinamen oder dem Änderungsdatum der Welt. Stände ohne verlässlich lesbares Erstellungsdatum sowie Sicherungen mit _vor-wiederherstellung werden von der Automatik ausgenommen und zählen nicht zum gewählten Limit. Zur Begrenzung der Laufzeit werden höchstens 20 alte Stände pro Durchlauf gelöscht, beginnend mit dem ältesten. Bei größeren Mengen die Regel erneut übernehmen oder beim nächsten Snapshot weiter bereinigen lassen. Fehler beenden den aktuellen Bereinigungslauf; ein gerade erfolgreich erstellter neuer Snapshot bleibt dabei erhalten.

Versteckte Instanzreste .blockdeck-before-restore-* und .blockdeck-restore-* unter /data/minecraft sind keine Einträge dieser Snapshot-Bereinigung und werden weiterhin nicht automatisch entfernt. Das Löschen eines Snapshots gibt wegen gemeinsam genutzter Datenblöcke nicht zwingend sofort entsprechend viel Platz frei. Vorhandene Profillöschung und Instanzdaten bleiben unabhängig davon.

## Profil löschen: optional „Alle Daten löschen“

„Profil löschen“ öffnet ein Fenster mit der standardmäßig ausgeschalteten Option „Alle Daten löschen“. Ohne Häkchen wird weiterhin nur das Profil samt gestopptem Container entfernt; Instanzordner und Snapshots bleiben erhalten. Mit Häkchen prüft BlockDeck zunächst die Daten und zeigt jeden zu löschenden Pfad an. Nach erneuter Bestätigung werden die eindeutig zugeordneten Snapshots einschließlich Sicherungen vor Wiederherstellungen, die erfassten Wiederherstellungsreste und zuletzt das aktive Instanz-Subvolume endgültig gelöscht. Danach werden Profil und alte Instanzzuordnungen entfernt.

Diese vollständige Datenlöschung ist nur für Btrfs-Instanzen direkt unter /data/minecraft verfügbar. Das letzte Profil bleibt erhalten. Laufende Server und Docker-Zugriffe, gemeinsam von mehreren Profilen verwendete Ordner, uneindeutige Snapshot-Zuordnungen, symbolische Links und verschachtelte Subvolumes verhindern die Datenlöschung. Vorher und unmittelbar vor jedem Löschbefehl werden Pfad und Subvolume-UUID geprüft. Ändert sich die Datenliste nach der Vorschau, muss sie erneut geprüft und bestätigt werden. Gelöscht wird ausschließlich über btrfs subvolume delete, niemals über rekursive Verzeichnislöschung.

Seit diesem Update werden bei erfolgreichen Wiederherstellungen zurückbehaltene Instanz-Subvolumes dem Profil zugeordnet und in die Löschliste aufgenommen. Versteckte Wiederherstellungsreste aus älteren Versionen oder fehlgeschlagenen Vorgängen ohne eindeutige Zuordnung können nicht sicher einem Profil zugeordnet werden und bleiben erhalten. Das Fenster weist darauf hin. Auch abweichend benannte externe Sicherungen werden nicht automatisch erraten oder gelöscht. Maßgeblich ist immer die konkret angezeigte Pfadliste.

Schlägt eine Löschung teilweise fehl, wird angehalten und das Profil bleibt zur Prüfung erhalten. Bereits gelöschte Subvolumes können nicht zurückgerollt werden; die Meldung nennt ihre Anzahl. Vor dem nächsten Versuch die Datenliste neu laden. Ein Test deckt diesen Teilfehler und das anschließende Fortsetzen ab. Die Aufbewahrungsregel schützt Wiederherstellungs-Sicherungen nur vor automatischer Bereinigung; bei ausdrücklich gewähltem „Alle Daten löschen“ sind auch diese enthalten.

## Lesbare Datumsanzeige für Snapshots

Die Snapshot-Liste zeigt Datum und Uhrzeit statt des internen Namens, zum Beispiel 17.10.2026, 14:35:21 Uhr. Verwendet wird das Btrfs-Erstellungsdatum, dargestellt in der Zeitzone des Browsers. Auch Bestätigungen zum Wiederherstellen, Löschen, Bereinigen und zum vollständigen Entfernen eines Profils verwenden diese lesbaren Angaben. Interne Dateinamen und API-Zuordnungen bleiben unverändert.

Ist das Btrfs-Erstellungsdatum nicht verfügbar, versucht die Anzeige Tag, Monat und Uhrzeit aus dem bisherigen Namen zu lesen. Da das alte Schema kein Jahr enthält, steht dann ausdrücklich „Jahr unbekannt“. Bei nicht lesbaren Daten erscheint „Erstellungsdatum unbekannt“. Das Änderungsdatum der Welt wird nicht als vermeintliches Snapshot-Erstellungsdatum angezeigt. Die Aufbewahrungsregel verwendet weiterhin ausschließlich verlässlich ermittelte Btrfs-Erstellungszeiten.

## Aktuell: Automatische Sicherungen und Sicherungen im laufenden Betrieb

In der Website heißt die Funktion jetzt „Sicherungen“. Interne Dateinamen, API-Routen und der tatsächliche Speicherort bleiben kompatibel; der Sicherungsort wird in der normalen Oberfläche nicht mehr angezeigt.

Im Sicherungsfenster gibt es „Automatische Sicherungen“: „Täglich sichern“ mit Uhrzeit und „Vor Modpack-Installation oder -Update sichern“. Beide Optionen sind anfangs ausgeschaltet und werden pro Profil gespeichert. Die Uhrzeit gilt in der lokalen Zeitzone des Mini-PCs; das Fenster zeigt die aktuelle Zeitzone an. Der Verwaltungsdienst prüft den Zeitplan ungefähr alle 30 Sekunden, auch bei geschlossener Website. Ist der Mini-PC oder Dienst zur eingestellten Zeit ausgeschaltet, wird nach dem Wiederanlauf eine noch ausstehende Sicherung des aktuellen Tages nachgeholt, sobald dessen Uhrzeit erreicht ist. Es wird nicht für jeden verpassten Tag eine neue Sicherung erzeugt. Fehler werden angezeigt und frühestens nach einer Stunde erneut versucht. Der Mini-PC und der Verwaltungsdienst müssen laufen.

Vor einer Modpack-Installation wird bei aktivierter Option die passende vorhandene Pack-Instanz gesichert (bevorzugt dieselbe Pack-Version, ansonsten die aktuelle bzw. zuletzt gespeicherte Instanz desselben Projekts). Bei einem neuen Projekt ist das aktuell ausgewählte Profil die Quelle. Schlägt die gewünschte Sicherung fehl, wird die Installation angehalten. Neue Pack-Versionen erhalten weiterhin ein eigenes Subvolume; bestehende Welten werden nicht in neue Pack-Versionen migriert. Schutzsicherungen vor Updates sind wie Sicherungen vor Wiederherstellungen von automatischer Bereinigung ausgenommen. Sie lassen sich ausdrücklich manuell löschen.

Sicherungen können bei laufendem Server erstellt werden. BlockDeck sendet über RCON save-off, prüft das anschließende save-all flush und erstellt dann den Btrfs-Snapshot. Im Anschluss wird save-on auch im Fehlerfall versucht. Ist das Speichern bereits vorher manuell ausgeschaltet gewesen, wird dieser Zustand beibehalten. Misslingt die Wiederaktivierung, wird dies dauerhaft beim Profil vermerkt; der Dienst versucht sie erneut, auch nach einem Neustart, und die Oberfläche zeigt einen Hinweis. Eine nicht bestätigte RCON-Speicherung führt zum Abbruch der Sicherung. Das Verfahren sichert den gespeicherten Weltstand, garantiert aber keine vollständige Anwendungskonsistenz beliebiger Mod-/Plugin-Datenbanken, die unabhängig davon schreiben; für solche Fälle bleibt eine Sicherung bei gestopptem Server die zuverlässigere Wahl.

Zum Wiederherstellen muss weiterhin jeder Serverprozess der Instanz gestoppt sein. Sicherungen löschen, Aufbewahrung ändern und die automatische Sicherung einstellen ist nun auch während des Betriebs möglich. Laufende Docker-Container, die direkt einen betreffenden Sicherungsstand benutzen, verhindern dessen Löschung. Andere Container mit Schreibzugriff auf die Instanz verhindern weiterhin eine Online-Sicherung. Die gewählte Aufbewahrungsregel gilt auch für tägliche Sicherungen. Das Erstellen allein löscht bei ausgeschalteter Aufbewahrung keine alten Sicherungen.

Diese Hinweise ersetzen die älteren Abschnitte, die für jede Sicherung einen gestoppten Server voraussetzen oder noch von einem fehlenden Hintergrund-Zeitplan sprechen. Vorhandene Wiederherstellungs-, Namens- und Pfadprüfungen bleiben bestehen.

## Profilkarten mit Sicherungszeiten, Laufzeitintervall und aktueller Minecraft-Version

Profilkarten zeigen „Letzte Sicherung“ und „Nächste Sicherung“ mit Datum und Uhrzeit. Letzte erfolgreich durch BlockDeck erstellte Sicherungen werden unmittelbar berücksichtigt, einschließlich Schutzsicherungen vor Updates und Wiederherstellungen. Für ältere externe Sicherungen ohne bisherige Erfolgsmeldung wird das letzte verlässlich lesbare Btrfs-Erstellungsdatum nachgeladen und bis zu fünf Minuten zwischengespeichert. Geplante Termine berücksichtigen tägliche Uhrzeit und Laufzeitintervall; angezeigt wird der früheste Termin. Ein überfälliger Termin wird als fällig markiert. Nach einem Fehler berücksichtigt die Anzeige die Wiederholungsfrist. Bei einem gestoppten Server ohne Tageszeitplan wird das Laufzeitintervall anstelle einer erfundenen Uhrzeit angezeigt.

Unter Sicherungen → Automatische Sicherungen gibt es zusätzlich „Nach Serverlaufzeit sichern“: Aus, 2, 3, 6 oder 12 Stunden. Neue Instanzen erhalten 3 Stunden als Standard. Bestehende Profile behalten zunächst ihre bisherigen Einstellungen; dort das gewünschte Intervall einschalten und speichern. Grundlage ist die Startzeit des tatsächlichen Docker-Containers, nicht die Laufzeit des Verwaltungsdienstes oder eines Browser-Tabs. Ein Serverneustart setzt den Ausgangspunkt neu. Nach einer erfolgreichen Sicherung während derselben Serverlaufzeit beginnt das Intervall ab dieser Sicherung erneut. Die Zeit eines gestoppten Servers zählt nicht mit. Der laufende Verwaltungsdienst prüft wie bisher etwa alle 30 Sekunden. Wenn zugleich eine tägliche Sicherung fällig ist, erfüllt eine einzige Sicherung beide Anforderungen. Einstellungen zur Aufbewahrung bleiben unabhängig und werden nicht automatisch zum Löschen alter Sicherungen aktiviert.

Beim Öffnen von „Neue Instanz“ wird die neueste stabile Java-Minecraft-Version aus Mojangs offizieller Versionsliste geladen und als konkrete Versionsnummer eingetragen. Die Liste wird im Dienst höchstens 15 Minuten zwischengespeichert. Schlägt die Abfrage fehl, erscheint ein Hinweis und die Version muss manuell eingetragen werden; es wird nicht still auf 1.21.1 zurückgefallen. Bereits vorhandene Instanzen und Modpack-Vorgaben werden nicht geändert. Die Verfügbarkeit des ausgewählten Modloaders oder von Paper für die aktuelle Minecraft-Version muss weiterhin passen; bei Bedarf eine unterstützte ältere Version wählen. Die Btrfs-Subvolume-Hinweise wurden aus dem normalen Erstellungsformular entfernt, die tatsächliche Speicherung bleibt unverändert.

Offizielle Versionsliste: https://piston-meta.mojang.com/mc/game/version_manifest_v2.json

## Neue Instanz: Sammelimport als Unterpunkt

„Alle vorhandenen Instanzen erkennen“ befindet sich jetzt unter Profile → + Neue Instanz → Vorhandene Instanzen hinzufügen. Der Sammelimport erzeugt weiterhin keine Duplikate und startet keine Server. Ergebnisse erscheinen danach bei der Profilliste.

## Modpack direkt im bestehenden Profil aktualisieren

Verwaltete Modpack-Profile haben den Knopf „Modpack aktualisieren“. Vorher den Server stoppen. Die Funktion sucht neuere unterstützte stabile Versionen desselben Modrinth- oder CurseForge-Projekts. Eine Version auswählen; dabei werden auch Minecraft-Version und Loader angezeigt. „Sichern, aktualisieren & starten“ erstellt zwingend eine Schutzsicherung und bricht bei deren Fehlschlag ab. Danach werden die Pack-Dateien im selben Instanzordner aktualisiert und der Serverstart angefordert. Profilname, Welt, Instanzpfad und Icon bleiben erhalten. RAM wird bei verfügbarer Pack-Empfehlung angepasst. Eine höhere Minecraft-/Loader-Version kann trotzdem Änderungen an Weltformat oder Konfigurationen bewirken; die neue Pack-Version muss auch auf den Spielgeräten installiert werden. Erfolg des Containerstarts bestätigt noch keinen fehlerfreien Minecraft-Start: Konsole auf Fehler und Done prüfen.

Die Sicherung vor diesem Update enthält zusätzlich die bisherige Pack-Auswahl. Wird sie wiederhergestellt, wird auch die Pack-Version im Profil zurückgesetzt. Dadurch wird beim anschließenden Start wieder der alte Pack-Installer verwendet. Dieser zusätzliche Pack-Eintrag wird vor dem Update in .blockdeck/pack-profile.json in der Instanz gespeichert und vor Pack-Overrides geschützt. Ältere Sicherungen ohne diese Datei behalten das bisherige Verhalten. Für diese Updatefunktion muss die Instanz als Btrfs-Subvolume unter /data/minecraft liegen; alte Installationen unter /opt/blockdeck/packs werden nicht automatisch verschoben. Bei einem nach der Sicherung fehlgeschlagenen Download oder Start bleibt die Sicherung erhalten. Ein automatisches Zurücksetzen einer teilweise aktualisierten laufenden Instanz erfolgt nicht; dafür den Server stoppen und die Sicherung wiederherstellen.

Die neue Updatefunktion sichert unabhängig vom optionalen Schalter „Vor Modpack-Installation oder -Update sichern“ immer. Dieser Schalter steuert weiterhin zusätzliche Sicherungen beim Installieren über die Suche. Die alte Suchfunktion legt andere Pack-Versionen weiterhin als getrennte Profile an; das neue Aktualisieren dagegen bleibt im bestehenden Profil und Ordner.

## Automatisch anmelden

Bei der direkt auf dem Mini-PC ausgelieferten Website einmal mit dem bisherigen Verbindungsschlüssel anmelden. Danach bleibt dieses Gerät bis zu 30 Tage angemeldet, auch nach Neuladen oder einem Neustart des Verwaltungsdienstes. Das zufällige Sitzungscookie ist HttpOnly, SameSite=Strict und auf der privaten HTTPS-Adresse zusätzlich Secure. Der Verbindungsschlüssel wird nicht in LocalStorage, SessionStorage oder einem lesbaren Browser-Cookie gespeichert. Auf dem Mini-PC werden nur Hashes der Sitzungsschlüssel mit Ablaufdatum und Bindung an den Verbindungsschlüssel in einer geschützten sessions.json gespeichert. Ändert sich der Verbindungsschlüssel, sind vorhandene Sitzungen ungültig. Es werden höchstens 64 Gerätesitzungen gespeichert.

„Abmelden“ widerruft die aktuelle Sitzung im Dienst und entfernt das Cookie. Auf anderen Geräten muss jeweils einmal angemeldet werden. Nach Ablauf, Cookie-Löschung oder im privaten Browserfenster ist eine erneute Anmeldung nötig. Die alte lokale Windows-Vorschau verwendet weiterhin einen nur im Tab gespeicherten Verbindungsschlüssel und übernimmt keine dauerhafte Anmeldung an einen fremden Ursprung. Frühere Hinweise, dass nach jedem Neuladen der selbst gehosteten Website neu angemeldet werden muss, sind damit überholt.

## Updates bei importierten Modpacks und RAM-Empfehlungen

Nach dem Dienst-Update den Browser vollständig neu laden. Server stoppen, dann auf der Profilkarte „Updates einrichten“ öffnen. Plattform wählen, Modpack-Link oder Projekt-ID eingeben, „Pack-Versionen laden“ anklicken und die tatsächlich bereits installierte Pack-Version auswählen. Nach „Zuordnung speichern“ erscheint „Modpack aktualisieren“. Das Einrichten startet keinen Server und installiert keine Mods. Beim späteren Update wird immer zuerst eine Sicherung erstellt. Für die Sicherung muss die Instanz als Btrfs-Subvolume unter /data/minecraft liegen.

Ein gültiges modrinth.index.json bzw. CurseForge-manifest.json liefert Minecraft und die genaue Loader-Version. Diese Angaben haben Vorrang vor alten Dateinamen und werden beim Import, Verknüpfen und Laden gespeicherter Instanzeinstellungen berücksichtigt. Für solche Packs und bereits verwaltete Packs wird der Erkennen-Knopf ausgeblendet. Die Manifestdateien enthalten nicht zwingend Plattform-Projekt-ID und API-Versions-ID; insbesondere Modrinths versionId ist keine verlässliche API-ID. Deshalb wird die Pack-Zuordnung nicht anhand eines ähnlichen Namens geraten. Existiert bereits eine BlockDeck-Pack-Zuordnung in .blockdeck/pack-profile.json, übernimmt der Sammelimport sie automatisch. CurseForge zeigt beim Einrichten bis zu 50 aktuelle Dateien; ein gültiger API-Schlüssel bleibt erforderlich.

Bei Installation, Zuordnung, Import und Update wird eine verfügbare RAM-Angabe übernommen. Lokale Servervorgaben aus user_jvm_args.txt bzw. run.sh/start.sh (-Xmx) haben bei Import und Zuordnung Vorrang; danach wird CurseForges minecraft.recommendedRam berücksichtigt. Dieser Manifestwert ist eine Launcher-Empfehlung und wird entsprechend beschriftet. Modrinths Standardformat enthält kein RAM-Feld; dort kann eine mitgelieferte Serverdatei eine Vorgabe liefern. Online werden nur Archive bis 16 MiB von offiziellen Modrinth-/CurseForge-CDNs geprüft. Ist keine auswertbare Vorgabe vorhanden, bleibt der bisherige RAM-Wert erhalten. Es erfolgt keine Schätzung aus Beschreibungstexten.

Angaben werden auf volle GiB aufgerundet, sofern sie zwischen 1 und 10 GB liegen. Größere Empfehlungen erscheinen als Hinweis zur manuellen Prüfung; der 16-GB-Mini-PC behält seinen bisherigen sicheren Grenzwert. Eine später manuell geänderte RAM-Einstellung wird nicht bei jedem Start zurückgesetzt; eine neue Pack-Version kann eine neue Empfehlung übernehmen. Die bestehende Kapazitätsprüfung für mehrere gleichzeitig laufende Server gilt weiterhin.

Das server-icon.png des ausgewählten Profils erscheint jetzt zusätzlich in der Übersicht. Fehlt es, wird das Ersatzsymbol angezeigt.

## Update-Einrichtung ohne Manifest gezielt einblenden

In /data/minecraft/<profil>/blockdeck-instance.json kann auf oberster Ebene, neben schema und settings, das Feld modpack_updates gesetzt werden. Beispiel für den vollständigen Aufbau (die eigenen bisherigen settings unverändert übernehmen):

```json
{
  "schema": 1,
  "modpack_updates": true,
  "settings": {
    "motd": "Meine BlockDeck-Welt",
    "version": "1.20.1",
    "loader": "FABRIC",
    "memory": "6",
    "gamemode": "survival",
    "difficulty": "normal",
    "max_players": "10",
    "view_distance": "8"
  }
}
```

true blendet die Modpack-Updatefunktion auch ohne Manifest ein. false blendet sie aus und sperrt die entsprechenden Dienstaktionen, auch bei einem bereits zugeordneten Modpack. "auto" oder ein fehlender Eintrag aktiviert sie nur bei gültigem Pack-Manifest oder bestehender Pack-Zuordnung. true und false sind JSON-Wahrheitswerte ohne Anführungszeichen; "auto" ist eine Zeichenkette. Ein ungültiger Wert wird auf der Profilkarte gemeldet. Das Feld gehört nicht in settings und bleibt beim späteren Speichern der Einstellungen erhalten.

Nach der Änderung die Website neu laden. Bei einem bisher nicht zugeordneten Profil erscheint „Updates einrichten“: Plattform wählen, Pack-Link oder Projekt-ID angeben, Pack-Versionen laden und die exakte bereits installierte Pack-Version auswählen. Ohne Manifest kann BlockDeck nicht gegenprüfen, welches Pack wirklich im Ordner liegt. Deshalb die Versionsangabe anhand der ursprünglichen Installation prüfen. Die Zuordnung selbst installiert und startet nichts. Danach steht „Modpack aktualisieren“ mit vorgeschalteter Sicherung bereit. Bei eigenen, nicht veröffentlichten Modsammlungen gibt es ohne Plattform-Projekt keine solchen Pack-Updates; dafür modpack_updates auf false oder "auto" belassen.

Auf normalen Profilkarten ist der frühere Knopf „Version & Loader neu erkennen“ entfernt. Minecraft und Loader lassen sich bei eigenen Profilen weiterhin unter Einstellungen bearbeiten.

## Spieler in der Übersicht

Die Übersicht zeigt für das ausgewählte Profil „Gerade online“ und die aufklappbare Liste „Bisherige Besucher“. Die Daten werden bei geöffneter Übersicht zusammen mit der bisherigen Aktualisierung etwa alle acht Sekunden nachgeladen; der Aktualisieren-Knopf lädt sie zusätzlich manuell. Online-Spieler werden über den Minecraft-Konsolenbefehl list per RCON abgefragt. Beim Start oder einer fehlgeschlagenen Abfrage erscheint ein Hinweis statt einer vermeintlich leeren Online-Liste. Bei gestopptem Server wird dies ausdrücklich angezeigt.

Frühere Besucher werden anhand der UUID-Dateien in playerdata und stats der aktuellen Welt ermittelt. Namen stammen aus usercache.json; Einträge im Namenscache allein zählen nicht als Besuch. Fehlt ein Name, wird die Spieler-ID gezeigt. Die Welt wird über level-name aus server.properties gewählt, sonst world. Ein Weltwechsel oder gelöschte Spielerdaten kann die Liste ändern; es wird keine vollständige Historie früherer Welten versprochen. Eine neu verbundene Person erscheint sofort in der Online-Liste, dauerhaft in der Besucherübersicht sobald Minecraft ihre Daten gespeichert hat. Es werden keine IP-Adressen angezeigt und keine externen Namensdienste angefragt. Zugang und Profile folgen denselben Anmeldeprüfungen wie die übrige Verwaltung.

## Erweiterte Verwaltung: Welten, Dateien, Spieler und Neustarts

Die Anleitung NEUE-FUNKTIONEN.md im selben Paket beschreibt die neuen Bereiche Welten und Dateien, bestätigte Serverzustände, kopierbare Heimnetz-/Tailscale-Adressen, Whitelist-/OP-/Sperrverwaltung, die Speicheranzeige, den Sicherungsexport und tägliche Neustarts mit Ankündigung und optionalem Warten auf einen leeren Server. Alle Funktionen beziehen sich auf das ausgewählte Profil. Vor Weltwechsel und Import wird zwingend eine Schutzsicherung angelegt; bestehende Welten werden nicht gelöscht. Sicherungsexporte haben keine feste Größenbegrenzung mehr und müssen für eine externe Sicherung im Browser auf einem anderen Datenträger gespeichert werden. Nur Weltexporte behalten die bisherige 2-GiB-Grenze. Für temporäre Archive muss auf dem Systemlaufwerk genug freier Platz sein.

Die neue Oberfläche benötigt zusätzlich web/management.js; der Dienst benötigt management.py. Deshalb immer das vollständige neue Paket entpacken und update.sh daraus ausführen. Das Update installiert beide Dateien. Danach Strg+F5 drücken. Neue Neustartpläne sind zunächst aus und müssen je Profil ausdrücklich aktiviert werden.

Die Docker-Variablen und das Verhalten vorhandener server.properties wurden mit der offiziellen Projektdokumentation abgeglichen: https://docker-minecraft-server.readthedocs.io/en/latest/configuration/server-properties/ .
