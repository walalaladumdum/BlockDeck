## Aufgeraeumte Profile und Spielerkarten

Profil loeschen, Updates einrichten und Ordnerdetails liegen unter Erweitert auf der Profilkarte. Unter Einstellungen liegen MOTD, Sichtweite und die genaue Modloader-Version unter Erweitert. Sicherungen und regulaere Modpack-Updates bleiben direkt sichtbar.

Spielerbezogene Aktionen stehen direkt in der jeweiligen Besucherkarte unter Spieler verwalten: Whitelist hinzufuegen/entfernen, OP vergeben/entziehen, Kick, Sperren und Entsperren. Jede Aktion fragt nach Bestaetigung. Der Server muss laufen; Kick erfordert einen als online bestaetigten Spieler. Ohne bekannten Spielernamen sind keine Aktionen moeglich. Der globale Whitelist-Schalter bleibt unter Serverzugang. Die lokalen Frontend-Tests pruefen auch den OP-Befehl aus einer Karte und das Sperren der Bedienung bei gestopptem Server.

## Eigene Sicherungsnachrichten

Unter Sicherungen die Chat-Ankuendigung aktivieren. Beginn und erfolgreicher Abschluss haben jeweils einen eigenen Schalter und einen frei editierbaren Text (maximal 300 Zeichen, eine Zeile). Nur einen Schalter aktivieren, um genau eine Nachricht zu senden. Die Texte werden exakt gesendet, ohne automatisch hinzugefuegten Praefix. Einstellungen speichern. Bestehende aktivierte Ankuendigungen behalten beide Standardnachrichten. Nachrichten erscheinen nur bei laufendem Server. 136 Python-Tests und beide Frontend-Pruefungen bestanden.

## 19.10.2026: Graphen und Chat bei Sicherungen

CPU und RAM werden nur noch als Graphen mit aktuellen Werten angezeigt. Verlauf: fuenf Minuten ab Oeffnen der Website. Unter Sicherungen kann je Profil die Option "Sicherungen im Minecraft-Chat ankuendigen" aktiviert und gespeichert werden. Standardmaessig ist sie aus. Bei laufenden Servern werden Beginn und erfolgreicher Abschluss gemeldet, auch fuer automatische Sicherungen. Chatfehler verhindern keine Sicherung. Bei gestopptem Server gibt es keine Chatnachricht.

135 Python-Tests und beide Frontend-Pruefungen bestanden. Auf dem Mini-PC vollstaendig entpacken, sudo bash update.sh ausfuehren und Strg+F5 im Browser druecken.

## Korrektur: Java fuer Paper und alte Online-Listen

Paper verwendet jetzt seine eigene empfohlene Java-Zuordnung. Alte Online-Antworten mit 1/20 und Spielernamen auf der Folgezeile werden gelesen. 134 Tests bestanden, einschliesslich Versionsgrenzen und Statistikformaten von 1.12.2 bis 26.3. Details und Testgrenzen: KOMPATIBILITAET.md. Die neue Java-Auswahl greift beim naechsten Start des gestoppten Servers.

## Neu: Paper-Plugins und Besucherstatistiken

Bei Paper ersetzt Plugins die Mods-Seite. Suche auf Modrinth und CurseForge mit erforderlichen Plattform-Abhaengigkeiten. Installation im plugins-Ordner bei gestopptem Server. CurseForge verwendet den vorhandenen API-Schluessel.

Besucher werden aus alten und neuen Minecraft-Spielerdaten, frueheren Welten und gespeichertem Besucherverlauf erkannt. Spielzeit, Tode, Mob- und Spielerkills stammen aus gespeicherten Weltstatistiken und koennen beim Spielen verzoegert sein. Fehlende Werte bleiben unbekannt. Zeiten verschiedener Welten werden nicht addiert.

Paket vollstaendig entpacken, `sudo bash update.sh` ausfuehren und die Website mit Strg+F5 neu laden. Laufende Minecraft-Container werden dabei nicht gestoppt.

# BlockDeck: die neuen Verwaltungsfunktionen

## Minecraft-Status bei gestoppten Profilen

Das ausgewählte gestoppte Profil antwortet am nächsten freien Spielport auf die Minecraft-Serverlisten-Abfrage mit „Server offline“ und 0 Spielern. Ports beginnen bei 25565 und zählen bei Bedarf hoch. Die Zuteilung berücksichtigt laufende Container und andere TCP-Dienste; gestoppte Profile reservieren nicht jeweils eigene Ports. Minecraft zeigt so, dass die Adresse erreichbar ist, während klar bleibt, dass gerade niemand beitreten kann. Beim Start und Neustart wird der Statusdienst am Port freigegeben.

Das vollständige Paket auf den Mini-PC kopieren und entpacken. Im entpackten Ordner:

```bash
sudo bash update.sh
```

Danach die Website mit Strg+F5 neu laden. Minecraft-Instanzen und bestehende Einstellungen bleiben erhalten. Die Funktionen wurden lokal mit simuliertem Docker/Btrfs und einer nachgebildeten Oberfläche geprüft; der echte Betrieb auf deinem Mini-PC ist anschließend zu prüfen.

## Übersicht

- **Spielbereit** erscheint erst, wenn Minecraft auf die Spielerabfrage antwortet. Ansonsten siehst du Start, gestoppten Server, Fehler oder Hinweise auf Neustartschleifen. Eine laufende Docker-Instanz allein gilt nicht als spielbereit.
- **Heimnetz- und Tailscale-Adresse** erscheinen mit Kopierknopf beim laufenden Server. Angezeigt wird der tatsächlich zugeordnete externe Spielport. Bei mehreren Netzwerkschnittstellen kann es mehrere Heimnetz-Adressen geben. Der Dienst ändert keine Firewall- oder Routereinstellungen; eine angezeigte Adresse ist kein Erreichbarkeitstest von deinem Spielgerät aus.
- **Freier Speicher** zeigt die Belegung des Laufwerks der Instanz, normalerweise /data. Unter 5 GiB freiem Platz wird die Anzeige hervorgehoben. Es handelt sich um die Belegung des Dateisystems, nicht um die exklusiv von einzelnen Btrfs-Sicherungen belegte Größe.
- **Spieler verwalten** befindet sich bei der Spielerliste. Du kannst einen angezeigten Namen anklicken oder einen Namen eintippen. Whitelist, OP-Rechte, Trennen, Sperren und Entsperren sind verfügbar. Auch die Whitelist selbst lässt sich ein- und ausschalten. Jede Aktion verlangt eine Bestätigung und einen laufenden, antwortenden Server. Die Antwort der Minecraft-Konsole erscheint als Meldung. Zugangslisten werden aus den Serverdateien gelesen; Änderungen können dort etwas verzögert erscheinen.

## Welten

Neuer Menüpunkt **Welten**: bestehende Welten auswählen, eine neue Welt auswählen oder ein Welt-ZIP importieren. Der Server muss gestoppt sein. Vor Wechsel und Import wird zwingend eine Btrfs-Sicherung der ganzen Instanz erstellt; schlägt sie fehl, wird die Aktion abgebrochen. Dazu muss die Instanz wie bisher unter /data/minecraft auf Btrfs liegen. Die bisherigen Weltordner werden nicht gelöscht. Schutzsicherungen vor Weltwechsel und Weltimport werden von der automatischen Bereinigung ausgenommen.

Neue Weltnamen bestehen aus Buchstaben, Zahlen, - oder _. Beim nächsten Start erzeugt Minecraft die neue Welt mit den vorhandenen Generator-/Seed-Einstellungen und Mods. Der Weltwechsel ändert level-name in server.properties; der Docker-Start übernimmt diesen Wert ausdrücklich, statt ihn wieder auf world zu setzen. Andere Eigenschaften, insbesondere MOTD und interner Spielport, bleiben dabei erhalten.

Ein ZIP muss genau eine Welt mit level.dat enthalten, entweder direkt im ZIP oder in einem gemeinsamen übergeordneten Ordner. Maximal 256 MiB Upload, 2 GiB entpackte Daten und 50.000 Einträge. Die Welt braucht passende Minecraft- und Mod-Versionen. Existierende Zielordner werden nicht überschrieben. Importe enthalten keine automatische Konvertierung von Weltformaten oder getrennten Paper-Nether/End-Ordnern.

**Herunterladen** exportiert eine gestoppte Welt als ZIP. Dieses ZIP kann wieder importiert werden. Während des Exports werden keine Weltdaten geändert.

## Dateien

Neuer Menüpunkt **Dateien**: Ordner durchsehen, Dateien herunterladen, neue Konfigurationsdateien/JARs/PNGs hochladen und Textkonfigurationen bearbeiten. Uploads überschreiben keine bestehenden Dateien. Bei verwalteten Modpacks bleibt der separate Upload von Mod-JARs gesperrt. Upload maximal 50 MiB, Texteditor maximal 1 MiB. Symbolische Verknüpfungen, interne BlockDeck-Verzeichnisse und Zugangsschlüssel bleiben verborgen.

Bearbeiten und Hochladen verlangen einen gestoppten Server; auch andere Container mit Zugriff auf dieselben Daten werden geprüft. Im Editor wird JSON vor dem Speichern geprüft. Wenn sich die Datei zwischen Öffnen und Speichern geändert hat, muss sie neu geladen werden. Der vorherige Inhalt wird unter .blockdeck/file-backups gesichert; es bleiben die letzten 30 Fassungen, die bei Bedarf am Mini-PC wiederhergestellt werden können.

Weltwechsel über server.properties sind im Editor gesperrt: dafür **Welten** verwenden, damit vorher gesichert wird. Spielmodus, Schwierigkeit, maximale Spieler und Sichtweite werden beim Speichern der root-server.properties mit BlockDecks Einstellungen abgeglichen. Eine bearbeitete blockdeck-instance.json wird ebenfalls geprüft und in die aktiven Einstellungen übernommen. Modpack-Version und Loader müssen weiter zur zugeordneten Pack-Version passen. Für besondere Zeichen in server.properties gegebenenfalls Unicode-Escapes verwenden.

## Sicherungen exportieren

Unter **Sicherungen → Exportieren** kannst du einen Sicherungsstand als portables TAR.GZ herunterladen und im Browser auf einer externen Festplatte, einem anderen PC oder NAS speichern. Server vorher stoppen und das zugehörige Profil auswählen. Die lokale Btrfs-Sicherung wird dabei nicht verändert oder gelöscht. Der Export ist eine Dateikopie, kein Btrfs-Send-Stream. Das Archiv enthält auch die Instanzkonfiguration und vorhandene Pack-Zuordnung; es gibt noch keinen Knopf zum Einspielen eines vollständigen externen TAR.GZ.

Sicherungsexporte haben keine feste Größen- oder Dateizahlgrenze mehr. Nur Weltexporte bleiben auf 2 GiB Quelldaten und 100.000 Dateien begrenzt. Für das temporäre Exportarchiv muss zusätzlich ausreichend Platz auf dem Systemlaufwerk vorhanden sein. Nach dem Download wird das temporäre Archiv entfernt. Während des Exports einer schreibgeschützten Sicherung bleibt die übrige Verwaltung erreichbar. Die exportierte Sicherung kann bis zum Abschluss nicht gelöscht werden. Es läuft höchstens ein Archivexport gleichzeitig; das verhindert mehrere große temporäre Archive nebeneinander. Die Website auf dem Mini-PC übergibt Sicherungen direkt an die Downloadverwaltung des Browsers, ohne sie vorher vollständig als Browser-Blob zu laden. Für diesen Download gibt es kein eingebautes 15-Minuten-Limit. In der separaten Vorschau wird, soweit unterstützt, direkt in eine ausgewählte Datei geschrieben; der ältere Fallback kann an Browser-Speichergrenzen stoßen. Das Archiv wird nicht automatisch auf ein externes Laufwerk verschoben.

## Geplante Neustarts

Unter **Einstellungen → Geplanter Neustart** eine tägliche Uhrzeit auf dem Mini-PC wählen und speichern. Die angezeigte Zeitzone ist die des Mini-PCs. Ein neuer Plan gilt ab dem nächsten Tag. Die Funktion läuft im Dienst weiter, auch bei geschlossener Website.

Der Server kündigt den Neustart 60 Sekunden vorher im Spiel an. Mit **Warten, bis niemand online ist** wird bei Spielern gewartet; tritt während des Countdowns jemand bei, wird der Neustart verschoben. Ist die Spielerabfrage nicht verfügbar, wird nicht auf Verdacht neu gestartet. Gestoppte Server werden nicht gestartet. Ein manuelles Stoppen oder Neustarten bricht einen gerade ausstehenden Countdown für diesen Tag ab. Der Dienst prüft ungefähr alle 30 Sekunden; die Uhrzeit ist deshalb nicht sekundengenau.

## Oberfläche

Profil-Icon, bestätigter Serverstatus, Verbindungsadressen und Spieler stehen in der Übersicht zusammen. Ordnerpfade der Profilkarten befinden sich unter **Erweitert**. Neue Funktionen beziehen sich immer auf das ausgewählte Profil; andere Instanzen laufen weiter.

## Adressen und RAM-Reserve aktualisiert

Der Standard-Spielport 25565 wird in kopierbaren Minecraft-Adressen weggelassen. BlockDeck zeigt Heimnetz, Tailscale und die automatisch erkannte Playit-Adresse. Bei CGNAT ist keine öffentliche IP-Adresse und keine Router-Portfreigabe nötig. Playit wird anhand des lokalen Tunnel-Zielports dem passenden Profil zugeordnet.

Für externe Spieler ohne Tailscale muss ein Minecraft-Java-Tunnel (TCP) in Playit auf den lokalen Port des Profils zeigen. BlockDeck ändert keine Router- oder Tunnel-Einstellungen.

Mit **Von außen testen** unter „Deine Minecraft-Adresse“ kann mcsrvstat.us den öffentlichen Minecraft-TCP-Tunnel prüfen. Dabei wird die Playit-Adresse an den Prüfdienst übermittelt; Ergebnisse können dort bis zu fünf Minuten zwischengespeichert sein. Der Test prüft nicht Simple Voice Chat über UDP.

Für Ubuntu ohne Desktop reserviert BlockDeck jetzt 1 GiB vom erkannten physischen RAM statt der bisherigen 3 GiB mit zusätzlicher 12-GiB-Gesamtgrenze. Bei exakt 16 GiB stehen somit bis zu 15 GiB für Containerlimits zur Verfügung; real erkannter RAM kann etwas darunter liegen. Die pro Server eingerechneten 2 GiB außerhalb des Java-Heaps bleiben bestehen. Die Anzeige des aktuellen Verbrauchs ist keine feste Verbrauchsobergrenze. Bereits laufende Container und ihr Speicherlimit werden bei weiteren Starts weiterhin berücksichtigt.

## Neue Instanz: vorhandenen Ordner erkennen

Der bisherige einzelne Importbereich unter Profile entfällt. Stattdessen + Neue Instanz öffnen und den gewünschten Ordnernamen unter /data/minecraft eintragen. Vor der Erstellung wird der Ordner geprüft. Existiert er, erscheinen zwei Möglichkeiten: Vorhandene Instanz importieren oder eine getrennte neue Instanz mit anderem Ordnernamen anlegen. Ein noch freier Name wie friends-2 wird vorgeschlagen und lässt sich ändern. Ein bereits registrierter Ordner bietet stattdessen die Auswahl seines vorhandenen Profils; es wird kein Duplikat angelegt.

Beim Import werden blockdeck-instance.json, ein passendes Pack-Manifest und gegebenenfalls eine vorhandene Pack-Zuordnung berücksichtigt. Können Version und Loader nicht erkannt werden, zeigt der Dialog dies an und verwendet die bewusst eingetragenen Formularangaben. Bei einer fehlerhaften vorhandenen Konfigurationsdatei wird der Import angehalten; eine neue Instanz in einem anderen Ordner bleibt möglich. Vor dem Import müssen Prozesse/Container mit Zugriff auf diesen Ordner gestoppt sein. Bestehende Mods und Welten werden nicht überschrieben oder verschoben.

Der Sammelimport bleibt unter + Neue Instanz → Vorhandene Instanzen hinzufügen erhalten.

## Mods suchen und mit Abhängigkeiten installieren

Unter Mods gibt es jetzt die Suche bei Modrinth und CurseForge. Die aktuelle Minecraft-Version und Fabric/Forge/NeoForge werden als Filter verwendet. Diese Einzelmod-Verwaltung ist für eigene Modloader-Profile vorgesehen; verwaltete Modpacks behalten ihre Pack-Verwaltung. CurseForge verwendet denselben bereits eingerichteten API-Schlüssel wie die Modpack-Suche. Bei gesperrter automatischer Verteilung wird kein Download umgangen.

Version & Abhängigkeiten prüfen erstellt eine Vorschau mit Versionsnamen und allen auf der Plattform als erforderlich eingetragenen Abhängigkeiten. Bevorzugt wird eine passende stabile Version; wenn nur eine passende Beta/Alpha verfügbar ist, ist der Kanal sichtbar. Eine ausdrücklich verknüpfte Modrinth-Abhängigkeitsversion wird berücksichtigt. Optionale oder bereits eingebettete Bibliotheken werden nicht zusätzlich heruntergeladen. Widersprüchliche Versionen, ausgewiesene Inkompatibilitäten und fehlende Abhängigkeiten führen zum Abbruch.

Vor Installation den Server stoppen und die Vorschau bestätigen. Zuerst werden alle neuen JARs heruntergeladen und anhand der Plattform-Prüfsummen geprüft. Vorhandene gleichnamige Dateien mit anderem Inhalt werden nicht überschrieben. Bereits passende Dateien bleiben erhalten. Doppelte Fabric-/Forge-/NeoForge-Mod-IDs werden vor dem Einspielen geprüft; auch andere bereits über die Suche installierte Versionen desselben Projekts werden nicht still ersetzt. Bei einem Fehler werden nur neu erzeugte Dateien des Vorgangs zurückgenommen. Die Zuordnung installierter Mods wird in der Instanz unter .blockdeck/mod-installations.json gespeichert.

Die Auflösung basiert auf Plattformangaben. Nicht deklarierte Bibliotheken, alle Versionsbereichsregeln im Inneren einzelner Mods und beliebige Konflikte zwischen Mods können damit nicht vollständig gelöst werden. Bei CurseForge ist die Client-/Server-Eignung nicht immer ausgezeichnet. Nach dem Start deshalb die Konsole prüfen. Die Suche nimmt keine automatischen Loader- oder Minecraft-Upgrades vor. Maximal 50 Mods pro Vorgang, 200 MiB pro Datei und 750 MiB neue Downloads insgesamt. Für Download und Einspielen wird Platz für temporäre und fertige Dateien geprüft.

Der separate Mod-Upload auf der Mods-Seite entfällt. Eigene Dateien lassen sich weiterhin unter Dateien in den mods-Ordner hochladen. Das ist unabhängig von der Suche.

Plattform-Dokumentation: https://docs.modrinth.com/api/operations/getversion/ und https://docs.curseforge.com/rest-api/ .

## CPU- und RAM-Verlauf

Die Übersicht zeigt zwei Graphen für das ausgewählte Profil: CPU und tatsächlicher Container-RAM-Verbrauch. Die Werte werden ungefähr alle acht Sekunden abgefragt. 100 Prozent CPU entspricht einem CPU-Kern, mehrere Kerne können daher über 100 Prozent liegen. RAM wird in GiB angezeigt; die Containergrenze wird für die Skala berücksichtigt.

Der Verlauf umfasst die letzten 15 Minuten, seit die Website geöffnet ist. Je Profil gibt es einen getrennten Verlauf. Fehlende Abfragen ergeben Lücken statt erfundener Nullwerte; ein gestoppter Server liefert dagegen echte Nullwerte. Beim Abmelden oder Neuladen wird der Verlauf verworfen. Es gibt keine dauerhafte Messdatenbank und keine Aufzeichnung bei geschlossener Website.

Dieses Update benötigt zusätzlich mod_catalog.py im Dienstverzeichnis. Das vollständige Paket enthält die Datei und installiert sie mit update.sh.
