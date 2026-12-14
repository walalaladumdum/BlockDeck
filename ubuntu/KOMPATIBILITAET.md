# Kompatibilitaetspruefung: Minecraft 1.12.2 bis 26.3

Stand: 18.10.2026. 134 Python-Tests und beide lokalen Frontend-Tests erfolgreich.

## Java-Auswahl

Die Tests pruefen 26 ausgewaehlte Release-Versionen und Hotfixes von 1.12.2 bis 26.3 fuer die allgemeine Zuordnung (ohne Loader sowie Vanilla/Fabric/Forge/NeoForge). Das bestaetigt die Auswahlregel, nicht die Existenz eines solchen Loaders fuer jede Minecraft-Version.

Allgemein: bis 1.16.5 Java 8; 1.17 Java 16; 1.18 bis 1.20.4 Java 17; ab 1.20.5 und 1.21 Java 21; 26.x Java 25.

Korrektur: Paper hat eine eigene Zuordnung gemaess offizieller Empfehlung: 1.12 bis 1.16.4 Java 11; 1.16.5 Java 16; 1.17 bis 1.19 Java 17; 1.20 bis 1.21.11 Java 21; ab 26.1 Java 25. 17 ausgewaehlte Paper-Versionen geprueft. Zusaetzlich prueft ein gemockter Docker-Start fuer fuenf Versionsgrenzen Image, Servertyp und VERSION zusammen.

Quelle: https://docs.papermc.io/paper/getting-started/
Java 25 ab 26.1: https://feedback.minecraft.net/hc/en-us/articles/44551668333837-Minecraft-Java-Edition-26-1

## Statistiken und Online-Spieler

14 Format-Beispiele fuer 1.12.2, 1.13.2, 1.14.4, 1.15.2, 1.16.5, 1.17.1, 1.18.2, 1.19.4, 1.20.4, 1.20.6, 1.21.11, 26.1, 26.2 und 26.3. Geprueft werden flache alte Statistikschluessel sowie minecraft:custom, play_one_minute und play_time; Spielzeit-Ticks / 20; Tode, Mob-Kills, Spieler-Kills und Weltzuordnung. Beide Ablagen playerdata/stats und players/data/players/stats werden getestet.

Zusaetzlich: fehlende Werte gegen echte Nullwerte; ungueltige Datentypen, negative Zahlen, boolesche Werte und zu grosse Zaehler; teilweise geschriebene Dateien; gleiche Spieler in verschiedenen Welten ohne Summierung; migrierte doppelte Statistikdateien mit Auswahl nach Speicherzeit; Namenscache, Besucherverlauf und nicht erreichbares RCON.

Korrektur: Online-Listen unterstuetzen jetzt auch das alte Format 'There are 1/20 players online:' und Namen in der Folgezeile. Unvollstaendige Antworten werden nicht als verlaessliche Offline-Liste ausgegeben. Ungueltige Statistik-Wurzelformate werden als Lesefehler erkannt, waehrend Besucher sichtbar bleiben.

## Grenzen

Die Statistikdateien sind gezielte synthetische Format-Beispiele, keine Aufzeichnung echter Starts jeder aufgefuehrten Version. Docker und RCON werden im Test simuliert. Kein echter Minecraft-Server, Modpack oder Plugin wurde fuer diese Matrix gestartet. Die Verfuegbarkeit historischer Paper-Builds und Java-Images sowie packeigene Java-Anforderungen ist damit nicht nachgewiesen. Versionsauswahl allein garantiert keine Kompatibilitaet aller Mods/Plugins. Spielzeit zeigt gespeicherte Spielticks (nominal 20 pro Sekunde), keine unabhaengig gemessene Echtzeit.

## Installation

Paket vollstaendig entpacken, im entpackten Ordner sudo bash update.sh ausfuehren, danach Website mit Strg+F5 neu laden. Die Java-Korrektur greift beim naechsten regulaeren Start eines gestoppten Servers; laufende Container werden vom Update nicht neu erstellt.
