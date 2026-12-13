# Solix View ☀️🔋

Eigenständige Home-Assistant-Integration, die die Daten der
[Anker-Solix-Integration](https://github.com/thomluther/ha-anker-solix) visualisiert –
im Stil von Cherry Tools (Kopfzeile mit Logo, Blöcke mit Statusleuchten, HA-Themenfarben, hell und dunkel).

![Solix View](docs/screenshot.png)

## Was das Panel „Solix View“ zeigt

| Block | Inhalt |
|---|---|
| Energiefluss | PV → Akku → Haus ⇄ Netz, animiert in Flussrichtung |
| Akku | Füllstand als Bild, Minimum/Maximum der letzten 24 h (Band und Markierungen), Reserve, Verlauf 24 h, Zeit bis voll/leer |
| Photovoltaik | Leistung aller 4 Module (mit Namen aus Anker Solix) und gesamt, Anteil der Nennleistung, Tagesertrag |
| Haus | Verbrauch je Phase L1/L2/L3 und gesamt |
| Netz | Bezug/Einspeisung jetzt, heute, Monat, Kosten und Vergütung |
| Wetter | aktuelles Wetter, Stundenvorhersage, Sonnenauf-/-untergang und **Prognose des Akkustands bei Sonnenuntergang** (nachts: bei Sonnenaufgang) |
| Auswertung | Autarkie und Eigenverbrauchsquote heute/Monat/Jahr, Ersparnis in € |
| Verlauf | PV, Haus und Netz der letzten 24 h (5-Minuten-Mittel) |
| Energie | 14 Tage / 12 Monate: PV, Verbrauch, Bezug, Einspeisung, Autarkie, Ersparnis |

Zusätzlich legt die Integration 23 Sensoren an (z. B. `Autarkie heute`, `Akku-Prognose Sonnenuntergang`,
`Ersparnis Monat`, `Hausverbrauch L1`), die in Dashboards und Automationen nutzbar sind.

## Rechenweg

* **Hausverbrauch je Phase:** Messen die Phasen-Sensoren am Netzanschluss (Anker Smart Meter, Shelly 3EM …;
  positiv = Bezug), wird auf der Einspeisephase die Ausgangsleistung der Solarbank addiert.
* **Autarkie** = (Verbrauch − Netzbezug) / Verbrauch. **Eigenverbrauch** = (PV − Einspeisung) / PV.
* **Ersparnis** = vermiedener Netzbezug × Strompreis + Einspeisung × Vergütung.
* **Prognose bei Sonnenuntergang:** Schritt-Simulation in 10-Minuten-Schritten bis Sonnenuntergang: PV-Profil
  aus Sonnenstand × Bewölkung der stündlichen Wettervorhersage (Kasten-Czeplak), skaliert auf einen
  PV-Prognose-Sensor, falls zugeordnet (Anker „Solar forecast today“ oder Forecast.Solar). Abgezogen wird
  die mittlere Ausgabe der Solarbank ans Haus; begrenzt auf Reserve und 100 %.
* Energien werden alle 10 s aus den Leistungen integriert und in `.storage/solix_view.data` gespeichert
  (Tage bleiben 400 Tage erhalten). Min/Max 24 h wird beim Start aus dem Recorder geholt.

## Installieren

* **Mit Batch (Windows):** `tools\auf_HA_kopieren.bat` neben den Ordner `solix_view` legen und starten –
  kopiert nach `\\homeassistant\config\custom_components\solix_view` (Samba-Add-on).
* **Manuell:** Ordner `custom_components/solix_view` nach `/config/custom_components/` kopieren.

Danach Home Assistant neu starten, *Einstellungen → Geräte & Dienste → Integration hinzufügen → Solix View*.
Die Entitäten der Anker-Solix-Integration werden automatisch vorgeschlagen; ändern lässt sich alles später
über *Konfigurieren*.

## Tests

```
python -m pytest tests/test_logic.py      # Rechenlogik
python tests/t_engine.py                  # Engine gegen echten HA-Kern (pip install homeassistant)
python tests/t_setup.py                   # Einrichtung, Sensoren, Optionen
```
