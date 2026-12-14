# BlockDeck auf deinem Ubuntu-Mini-PC

## Serverstatus auch bei gestopptem Server

Wenn das ausgewählte Profil gestoppt ist, beantwortet BlockDeck den Minecraft-Serverlisten-Ping am nächsten freien Spielport mit „Server offline“ und 0 Spielern. Der Eintrag ist damit als erreichbar erkennbar, ein Beitritt ist nicht möglich. Ports beginnen bei 25565 und zählen bei Bedarf hoch. BlockDeck reserviert nicht für jedes gestoppte Profil einen eigenen Port. Beim Start oder Neustart wird der Statusdienst freigegeben. Die Adresse bleibt auch bei gestopptem Profil sichtbar.

**Neu: Website direkt auf dem Mini-PC betreiben.** Für Installation und Nutzung ohne Sites-Veröffentlichung zuerst START-HIER.md lesen. Die folgenden Abschnitte enthalten ergänzende Hinweise und die bisherige Sites-/Vorschau-Einrichtung; für die neue lokale Website ist keine Veröffentlichung nötig.

## Modrinth-Reparatur für Claws of Berk 3.2.7

Server stoppen und einmalig den Dienst mit `sudo bash update.sh` aus dem aktuellen Paket aktualisieren. Prüfen, dass im Dashboard für das Modrinth-Profil MQkboJhx / RJlU2nN4 die Instanz /data/minecraft/claws-of-berk ausgewählt ist. Danach im entpackten Paket ohne sudo ausführen:

    python3 repair-instance.py --instance "/data/minecraft/claws-of-berk" --provider modrinth

Die Abfrage für den gestoppten Server mit JA bestätigen. Es werden ausschließlich die drei im Crashprotokoll genannten Dateien ToroHealth, FastQuit-Forge und EnhancedBlockEntities-Reforged in .blockdeck/disabled-client-mods innerhalb der Instanz gesichert. Die Welt und andere Mods werden nicht verändert. Schreibrechte in der Instanz sind erforderlich; Btrfs-Subvolumes werden nicht verschoben oder umgewandelt. Ein vorheriger Snapshot im gestoppten Zustand ist möglich.

Die Modrinth-Ausschlüsse werden in .blockdeck/modrinth-exclusions.json gespeichert. BlockDeck übergibt beim nächsten Start MODRINTH_EXCLUDE_FILES, MODRINTH_OVERRIDES_EXCLUSIONS und MODRINTH_FORCE_SYNCHRONIZE an den Installer. Damit gelten sie sowohl für Dateien aus dem Pack-Index als auch aus Overrides. Auf dem Spielgerät verbleiben die Mods. Bestehende CurseForge-Ausschlüsse werden nicht ersetzt.

Anschließend im Dashboard Starten wählen, nicht nur Neustart: Erst ein neu erstellter Container übernimmt die Ausschlussvariablen. Keine Neuinstallation des Modpacks auswählen. Diese gezielte Reparatur deckt die drei bekannten Fehler ab; weitere Modpack-Probleme können erst beim nächsten echten Start erkannt werden.

## Vorhandene Instanzen auf der Btrfs-Partition /data verwenden

Einmalig das aktuelle Paket entpacken und `sudo bash update.sh` ausführen. Das Update erlaubt dem Dienst zusätzlich Schreibzugriff auf /data/minecraft. Es verschiebt keine Instanzen und verändert keine Btrfs- oder ext4-Dateisysteme.

In der Website neu verbinden, Server stoppen, Einstellungen öffnen und unter Vorhandene Instanz die Ordner laden. Den passenden Ordner unter /data/minecraft auswählen und Für das aktuelle Profil verwenden bestätigen. Pack und Minecraft-Version müssen zur vorhandenen Instanz passen. Die Zuordnung gilt nur für das aktuelle Profil und bleibt nach einem Versionswechsel für das alte Profil gespeichert. Zum Neu-Zuordnen muss der Server gestoppt sein. Der nächste Start bindet den gewählten Ordner direkt als /data im Container ein. Der Installer kann dort Mods und Konfigurationen aktualisieren. Vorher eine eigene Sicherung oder einen Btrfs-Snapshot anlegen und alle anderen Serverprozesse für diese Instanz stoppen.

mods, config, Welt und weitere Dateien bleiben direkt in /data/minecraft/INSTANZ. Es erfolgt keine automatische Migration von /opt/blockdeck und keine automatische Erstellung neuer externer Instanzen. Noch nicht zugeordnete Profile verwenden ihre bisherigen BlockDeck-Verzeichnisse. BlockDeck greift auf eine externe Instanz nur zu, wenn /data als eigener Mount erkannt wird; damit wird bei fehlender Partition nicht versehentlich auf das Root-Dateisystem geschrieben. Verschachtelte Instanzen und symbolische Verknüpfungen sind nicht auswählbar.

Für die drei problematischen Client-Mods deines Claws-of-Berk-Packs ist zusätzlich ein Reparaturskript enthalten, das ohne Administratorrechte arbeiten kann, wenn dein Ubuntu-Benutzer Schreibrechte in der gewählten Instanz hat:

    python3 repair-instance.py --instance "/data/minecraft/DEIN-ECHTER-ORDNERNAME"

Vorher jeden Server dieser Instanz stoppen und die Abfrage bestätigen. DEIN-ECHTER-ORDNERNAME ersetzen. Die drei Dateien werden innerhalb der Instanz nach .blockdeck/disabled-client-mods verschoben; die Ausschlüsse liegen in .blockdeck/curseforge-exclusions.json. BlockDeck berücksichtigt sie bei CurseForge-Starts dieser ausgewählten Instanz. Andere Mods und die Welt werden nicht verschoben. Bei Dateien ohne passende Schreibrechte bricht das Skript ab; es ändert keine Eigentümer oder Dateirechte.

Der Container übernimmt für externe Instanzen die numerische Benutzer- und Gruppen-ID des Instanzordners, soweit sie nicht root sind. Geheimnisse und Dienstdateien bleiben unter /opt/blockdeck geschützt. Für deren Einrichtung und Dienst-Updates bleibt sudo notwendig; durch den Datenpfad allein läuft der Verwaltungsdienst nicht ohne Administratorrechte. Für normale Website-Aktionen ist weiterhin kein Terminal-sudo nötig.

## Vorhandene Installation für die lokale Vorschau aktualisieren

Das aktuelle Paket auf dem Mini-PC entpacken. Im entpackten Ordner ausführen:

    sudo bash update.sh

Dabei werden nur der Verwaltungsdienst ersetzt und dessen Dienst neu gestartet. Verbindungsschlüssel, Einstellungen und Minecraft-Daten bleiben erhalten. Die vorherige Dienstdatei wird als /opt/blockdeck/agent.py.previous gesichert.

Danach darf sich auch die lokale Vorschau unter http://127.0.0.1:4174 oder http://localhost:4174 verbinden. Öffne die Vorschau auf dem Rechner, auf dem der Vorschau-Server läuft; gib unter Verbindung weiterhin die HTTPS-Adresse des Mini-PCs aus Tailscale Serve und deinen bisherigen Verbindungsschlüssel ein. Tailscale muss auf beiden Geräten aktiv sein. Der Browser kann eine Freigabe für das lokale Netzwerk benötigen. Die Vorschau ist damit noch nicht veröffentlicht und läuft nicht automatisch auf dem Mini-PC.

## 1. Installieren

Paket auf den Mini-PC kopieren und entpacken. Terminal im entpackten Ordner öffnen:

    sudo bash install.sh

Die Installation benötigt Internet, sudo-Rechte und ein Ubuntu mit systemd. Sie installiert Docker und Python aus den Ubuntu-Paketquellen. Vor Änderungen bestätigst du die Minecraft-EULA. Noch kein Minecraft-Server wird gestartet. Standard: Minecraft Java 1.21.1, Fabric, 6 GB Java-RAM; unter Einstellungen vor dem Start anpassbar. Der Container erhält zusätzlich 2 GB Spielraum außerhalb des Java-Heaps.

Den angezeigten Verbindungsschlüssel aufbewahren; niemals im Chat teilen. Er liegt nur auf deinem Mini-PC in /opt/blockdeck/token. Er ist auch später mit `sudo cat /opt/blockdeck/token` abrufbar.

## 2. Privates HTTPS einrichten

Tailscale nach https://tailscale.com/download/linux auf dem Mini-PC installieren und anmelden. Auch auf dem Gerät, auf dem du das Dashboard öffnest, Tailscale installieren und im selben privaten Netzwerk anmelden.

    sudo tailscale serve --bg 8787

Falls Tailscale zum Aktivieren von HTTPS auffordert, dem angezeigten Link folgen. Nicht `tailscale funnel` verwenden. Serve macht die Verwaltung nur im privaten Tailscale-Netz erreichbar. Dokumentation: https://tailscale.com/docs/reference/tailscale-cli/serve

## 3. Dashboard verbinden

https://blockdeck-mini-pc.jovialtrail3.chatgpt.site öffnen. Unter Verbindung die von Serve angezeigte HTTPS-Adresse (ohne Pfad) und den Schlüssel eintragen. Falls dein Browser nach Zugriff auf das lokale Netzwerk fragt, für diese Website erlauben. Der Schlüssel bleibt im Arbeitsspeicher dieses Tabs; nach dem Neuladen erneut verbinden. Die Website sendet die Verwaltungsanfragen direkt von deinem Browser an den Mini-PC.

## 4. Minecraft starten

Unter Einstellungen Version und Loader passend zu deinen Mods wählen. Dann Starten. Beim ersten Start lädt Docker das Image `itzg/minecraft-server:latest`, Java und die Serverdateien; das kann mehrere Minuten dauern. Das ist keine garantierte Versionsfixierung des Container-Images. Im privaten Heimnetz sind 6 GB ein Startwert; die tatsächliche Leistung hängt auch von CPU und Mods ab. Der Status „Läuft“ bezeichnet den laufenden Container. Erst wenn in der Konsole „Done“ erscheint, ist Minecraft bereit. Wenn cpupower vorhanden ist und der Prozessor die Governor unterstützt, nutzt BlockDeck performance, solange mindestens ein Server läuft, und wechselt ohne laufende Server auf powersave. Das kann Stromverbrauch und Wärme unter Last erhöhen; der normale Governor passt die Leistung bereits dynamisch an.

Beim ersten Download kann ein Zeitlimit auftreten. Warte kurz und prüfe Status/Konsole, bevor du erneut startest. Die Website fragt den Status alle acht Sekunden ab.

## 5. Mods

Nur vertrauenswürdige Minecraft-Server-Mods als .jar hochladen, höchstens 50 MB pro Datei. Server zuerst stoppen. Dateinamen nur mit Buchstaben, Zahlen, Punkt, +, - und _. Minecraft-Version und Fabric/Forge/NeoForge müssen genau zum Mod passen. Abhängigkeiten (z. B. Fabric API) separat installieren. Client-Mods wie reine Grafik-Mods gehören nicht auf den Server. Nach dem Upload starten und Konsole prüfen. Keine automatische Kompatibilitätsprüfung oder Mod-Suche integriert.

## 5a. Modpacks direkt suchen und installieren

Aktuelles Paket entpacken und bei vorhandener Installation `sudo bash update.sh` ausführen. Website neu laden und erneut verbinden. Unter Modpacks nach einem Namen suchen oder das leere Suchfeld absenden, um häufig heruntergeladene Packs zu finden. Die Suche läuft über den Mini-PC zur öffentlichen Modrinth-API; dazu ist kein Modrinth-Konto oder API-Schlüssel nötig. Der Mini-PC benötigt Internetzugang.

Server stoppen, Versionen anzeigen und eine konkrete Version auswählen. Unterstützt werden als serverfähig gekennzeichnete Modrinth-Modpacks mit .mrpack-Dateien für Fabric, Forge und NeoForge. CurseForge ist über die separate Anbieter-Auswahl und einen eigenen API-Schlüssel verfügbar; Quilt ist noch nicht integriert. Nicht jedes als serverfähig deklarierte Pack startet ohne Nacharbeit. Mit Installieren & starten den Wechsel bestätigen. Docker lädt beim Containerstart den Inhalt und den Loader. In der Konsole bis Done warten; Downloadfehler, inkompatible Mods oder fehlender Speicher werden dort sichtbar. Bei einem Zeitlimit nicht mehrfach blind installieren: zuerst Status und Konsole prüfen. Der ausgewählte Profilname bestätigt die Auswahl, nicht den erfolgreichen Minecraft-Start.

Jede Pack-Version erhält ein eigenes Verzeichnis unter /opt/blockdeck/packs/PROJEKT-ID/VERSIONS-ID. Der ursprüngliche Server bleibt unter /opt/blockdeck/data. Ein Versionswechsel übernimmt deshalb keine bisherige Pack-Welt; beim erneuten Auswählen derselben Version wird deren bisheriges Verzeichnis wiederverwendet. Auf Zum ursprünglichen Server wechseln, um die ursprüngliche Welt zu nutzen; danach Starten wählen. Keine Weltverzeichnisse werden beim Wechsel gelöscht. Das ersetzt keine Sicherung auf einem anderen Datenträger. Sichere bei Modpacks auch /opt/blockdeck/packs.

Version und Loader werden bei einem Modpack vorgegeben. Die übrigen Einstellungen und das RAM-Limit bleiben konfigurierbar. Die verwalteten Pack-Mods können nicht einzeln über den Upload verändert werden. Alle Spieler müssen dieselbe Pack-Version auf ihrem Spielgerät installieren. Für den Mini-PC bleiben höchstens 10 GB Java-RAM wählbar; sehr große Packs sind gegebenenfalls ungeeignet.

Technische Dokumentation: https://docker-minecraft-server.readthedocs.io/en/latest/types-and-platforms/mod-platforms/modrinth-modpacks/

## Spielen ohne öffentliche IP: Playit und Tailscale

Bei CGNAT brauchst du keine öffentliche IP-Adresse und keine Router-Portfreigabe. Für Freunde ohne Zusatzprogramm verwendest du Playit: Im Playit-Dashboard einen Minecraft-Java-Tunnel (TCP) zum lokalen Spielport des Profils anlegen. BlockDeck liest den installierten Ubuntu-Playit-Agenten aus und ordnet dessen Adresse anhand des lokalen Zielports dem passenden Profil zu. Falls kein Tunnel erkannt wird, kann die Adresse unter Einstellungen weiterhin manuell als Ersatz eingetragen werden.

Als private Alternative oder Ausweichweg kannst du Tailscale verwenden. Auf dem Mini-PC und bei deinen Freunden muss Tailscale laufen. In der Tailscale-Verwaltung den Mini-PC über „Share“ mit den Freunden teilen; sie müssen die Einladung annehmen. In BlockDeck erscheint die Tailscale-Spieladresse automatisch, sobald Tailscale am Mini-PC verbunden ist. Im Minecraft-Mehrspielermenü verbinden sie sich mit dieser Adresse. Den Port nur ergänzen, wenn BlockDeck ihn anzeigt.

Wenn der Freund bereits im selben Tailnet ist, ist keine Gerätefreigabe nötig. Mit einer Gerätefreigabe erhält der Freund Zugang zum Mini-PC und zum Spielport. Teile daher nur mit Personen, denen du vertraust. Die Verwaltung von BlockDeck bleibt weiterhin durch den Verbindungsschlüssel geschützt.
## Playit: Minecraft und Simple Voice Chat

BlockDeck stellt Playit nicht selbst bereit. Playit muss auf dem Mini-PC laufen und mit deinem Konto verbunden sein. Bei der Ubuntu-Installation liest BlockDeck die Schlüsseldatei des Playit-Agenten nur lokal auf dem Mini-PC und fragt darüber die Tunnel-Adressen ab; der Schlüssel wird nicht an den Browser ausgegeben. Die Erkennung verwendet standardmäßig `/etc/playit/playit.toml` (anpassbar über `PLAYIT_SECRET_FILE`). Tunnel werden anhand ihres lokalen Zielports den Profilen zugeordnet. Eine manuelle Ersatzadresse bleibt unter Einstellungen verfügbar.

Im Playit-Dashboard richtest du pro Profil einen Minecraft-Java-Tunnel (TCP) auf den lokalen Profil-Port ein. Den Zielport zeigt BlockDeck in diesem Einstellungsbereich; während eines Laufs auch in der Profilkarte. BlockDeck behält den zugewiesenen lokalen Profil-Port bei, sofern ihn kein anderer laufender Docker-Dienst belegt.

Bei laufendem Server kannst du unter „Deine Minecraft-Adresse“ auf **Von außen testen** klicken. mcsrvstat.us prüft die öffentliche Minecraft-TCP-Adresse; dabei wird die Playit-Adresse an diesen Prüfdienst übermittelt. Ergebnisse können dort bis zu fünf Minuten zwischengespeichert sein. Simple Voice Chat (UDP) wird nicht mitgeprüft.

Simple Voice Chat wird in Mod- und Plugin-JARs sowie Serverkonfigurationen erkannt. Richte in Playit zusätzlich einen UDP-Tunnel ein, dessen lokaler Zielport dem Profil-Port entspricht. BlockDeck liest die öffentliche UDP-Adresse aus dem Playit-Agenten, ordnet sie über diesen Zielport dem Profil zu, veröffentlicht UDP im Container und trägt die Adresse in die Serverkonfiguration ein. Nach Änderungen den Server neu starten. Spieler müssen Simple Voice Chat ebenfalls installiert haben. Verbindung im Spiel über `/voicechat test Spielername` prüfen.


Nur Simple Voice Chat wird automatisch eingerichtet. Andere Sprachchat-Mods haben möglicherweise eigene Ports und Einstellungen. Moderne Properties- und ältere Forge-TOML-Konfigurationen werden unterstützt. Die Minecraft-Java-Adresse verwendet weiterhin den TCP-Tunnel; der Sprachchat benötigt den zusätzlichen UDP-Tunnel.
## 6. Spielen und Daten sichern

### CurseForge einrichten

Das neueste Paket entpacken und bei vorhandener Installation `sudo bash update.sh` ausführen. Für die direkte Suche einen eigenen CurseForge-API-Schlüssel über https://console.curseforge.com/ erstellen. Danach im entpackten Ordner auf dem Mini-PC ausführen:

    sudo python3 configure-curseforge.py

Das Programm fragt den Schlüssel verdeckt ab, prüft ihn ausschließlich bei https://api.curseforge.com und speichert ihn unter /opt/blockdeck/curseforge.key mit Eigentümer root, Gruppe 1000 und Dateirechten 640 (Container-Lesezugriff); das übergeordnete Verzeichnis bleibt root-exklusiv mit Rechten 700. Der Schlüssel wird nie ans Dashboard zurückgegeben und gehört nicht in den Chat. Kein Neustart für die Schlüsseländerung nötig. Bei bereits laufendem CurseForge-Container vor der nächsten Installation stoppen und neu starten, damit die neue Schlüsseldatei eingebunden wird.

Website neu laden, erneut verbinden und unter Modpacks als Anbieter CurseForge auswählen. Suche und Versionsabfrage benötigen den eigenen Schlüssel. Die Installation verwendet AUTO_CURSEFORGE mit fest angehefteter Hauptdatei-ID; die zugehörige Serverpack-Datei wird nicht als Hauptdatei ausgewählt. Zur Auswahl stehen bis zu 50 aktuelle Dateien, gefiltert auf verfügbare Fabric-/Forge-/NeoForge-Versionen mit zugeordnetem Serverpack. Einige Projekte oder einzelne enthaltene Mods erlauben keine automatischen Downloads. Solche Inhalte werden nicht umgangen; die Konsole kann auf nötige manuelle Downloads hinweisen. Solche Packs sind mit diesem automatischen Ablauf gegebenenfalls nicht vollständig installierbar.

CurseForge-Welten liegen getrennt unter /opt/blockdeck/packs/curseforge/PROJEKT-ID/DATEI-ID. Die bestehenden Modrinth-Pfade und die ursprüngliche Welt bleiben unverändert. Auch diese Verzeichnisse separat sichern. Die CurseForge-Konsole kann für die Schlüsselerstellung ein Konto, eine Projektfreigabe oder weitere Schritte verlangen. Ohne gültigen Schlüssel bleibt Modrinth nutzbar. Live-Downloads über deinen Schlüssel können erst nach deiner Einrichtung geprüft werden.

API-Dokumentation: https://docs.curseforge.com/rest-api/
Docker-Integration: https://docker-minecraft-server.readthedocs.io/en/latest/types-and-platforms/mod-platforms/auto-curseforge/

Minecraft Java: im Heimnetz die IP des Mini-PCs mit Port 25565 verwenden. Ein separater PC als Spielgerät ist nötig. Freunde außerhalb des Heimnetzes können über ein passend freigegebenes privates Tailscale-Netz spielen; für öffentlichen Zugang brauchst du eine eigene Netzwerkkonfiguration. Das Paket verändert keine Router- oder Firewall-Regeln. RCON wird nicht nach außen veröffentlicht. Der Minecraft-Port wird vom Docker-Container auf allen Host-Netzwerkschnittstellen veröffentlicht. Microsoft/Mojang-Anmeldung bleibt aktiv.

Vor Mod-, Versions- oder Loaderwechsel den Server stoppen und /opt/blockdeck/data vollständig an einen anderen Ort kopieren. Keine automatische Sicherung enthalten. Keine Welten beim Loaderwechsel blind übernehmen. Eine vorhandene Installation unter dem Docker-Namen blockdeck-minecraft darf nicht anderweitig genutzt werden. Gestoppte Container werden beim Start neu erstellt, die Daten bleiben im Verzeichnis erhalten.

## Fehlerhilfe

- Dienst prüfen: `sudo systemctl status blockdeck`
- Dienstprotokoll: `sudo journalctl -u blockdeck -n 80`
- Minecraft-Ausgabe: `sudo docker logs --tail 100 blockdeck-minecraft`
- Verbindung prüfen: Tailscale auf beiden Geräten aktiv? HTTPS-Adresse korrekt? Schlüssel richtig? Browserzugriff auf lokale Netzwerke erlaubt?
- Tailscale Serve prüfen: `tailscale serve status`
- Bei nicht startender Welt die Minecraft-Konsole auf falsche Java-Version, Mod-Abhängigkeiten oder inkompatible Loader prüfen.

## Technische Grenzen

Verwaltet mehrere gespeicherte Java-Serverprofile mit getrennten Ports und Instanzordnern. Profilwechsel und Parallelbetrieb sind in START-HIER.md beschrieben. Kein Bedrock, kein Dateimanager, keine automatische Sicherung und keine garantierte Kompatibilitätsprüfung. Der Verwaltungsdienst bindet nur 127.0.0.1:8787 und erlaubt Browseranfragen von deiner BlockDeck-Website sowie den beiden oben genannten lokalen Vorschau-Adressen auf Port 4174. Jede Anfrage benötigt den Schlüssel. Der Dienst läuft mit Docker-Rechten; diese entsprechen weitreichenden Rechten auf dem Mini-PC. Er führt ausschließlich fest vorgegebene Docker-Operationen aus, keine Shell-Befehle aus dem Browser.

Server-Image und Konfiguration: https://docker-minecraft-server.readthedocs.io/en/latest/

## Anhalten

Minecraft über das Dashboard stoppen. Verwaltungsdienst anhalten: `sudo systemctl disable --now blockdeck`. HTTPS-Freigabe beenden: `sudo tailscale serve --https=443 off`. Daten werden dabei nicht gelöscht.
