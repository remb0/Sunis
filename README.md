<div align="center">
  <img src="custom_components/sunis/www/logo.png" width="116" alt="Sunis-logo">
  <h1>Sunis</h1>
  <p><strong>Zonwering voor Home Assistant met een zichtbare beslisflow.</strong></p>
  <p>
    <a href="https://github.com/remb0/Sunis/releases">Releases</a> ·
    <a href="#installatie">Installatie</a> ·
    <a href="#overstappen-van-sunscreen">Overstappen</a>
  </p>
  <a href="https://github.com/remb0/Sunis/actions/workflows/checks.yml"><img src="https://github.com/remb0/Sunis/actions/workflows/checks.yml/badge.svg" alt="Build en tests"></a>
</div>

Sunis beslist wanneer een zonnescherm uitschuift of intrekt. De kaart toont per besluit de gewenste en gemelde stand, de doorslaggevende regel, de gevolgde beslisstappen en de metingen achter de criteria. Sunis is de opvolger van [Sunscreen](https://github.com/remb0/Sunscreen).

![Sunis-beslisflow met weermetingen, beslisstappen en bediening](docs/sunis-beslisflow.png)

## Instellingen

Elke instelling toont **Huidig**, **Mijn nieuwe waarde** en **Advies**. Het ⓘ-icoon legt de werking uit. Bij een numeriek of direct toepasbaar advies vult **Overnemen** de conceptwaarde in. **Bekijk effect** rekent de opgeslagen en conceptinstellingen door op dezelfde metingen. **Opslaan** maakt de conceptwaarden actief in de gekozen modus.

![Sunis-instellingen met huidige waarde, conceptwaarde, advies en vergelijkende preview](docs/sunis-instellingen.png)

| Groep | Instelbaar |
| --- | --- |
| Weerbeveiliging | Windsnelheid, windvlagen, aparte vrijgavegrenzen, regen, ouderdom van weerdata, wachttijd bij bronuitval en vrijgave na alarm. |
| Comfort | Binnen- en buitentemperatuur, instraling voor uitschuiven en intrekken, UV, azimutbereik en zonnehoogte. Een leeg temperatuur- of UV-criterium laat alleen de meting zien. |
| Tijd en bediening | Dagvenster, seizoen, minimumduur van een comfortbesluit, wachttijd na een verzoek en duur van tijdelijke schaduw. Dagvensters en seizoenen mogen over hun grens heen lopen. |
| Meldingen en export | Mobiele meldactie met dashboardlink, meldingen in schaduwmodus en Google Sheets-export op besluiten of periodiek. |
| Bronnen | Scherm, sensoren, plaatselijk windalarm, zon en optionele weerentiteit. |

## Installatie

Sunis ondersteunt één scherm per Home Assistant-instantie. Gebruik **Home Assistant 2026.12.0 of nieuwer**. De kaart is Nederlandstalig.

1. Voeg in HACS [remb0/Sunis](https://github.com/remb0/Sunis) als **aangepaste repository** toe met type **Integratie**, installeer Sunis en herstart Home Assistant. Bij handmatige installatie kopieer je de map `custom_components/sunis` uit de release naar de gelijknamige locatie in je configuratiemap.
2. Open **Instellingen → Apparaten en diensten → Integratie toevoegen → Sunis**. Kies je cover, wind, regenverwachting, instraling en zon. Kies ook de comfortbronnen die je wilt gebruiken. Een plaatselijk windalarm kun je toevoegen zodra je hebt geverifieerd dat **Aan** voor windalarm staat.
3. Voeg bij **Instellingen → Dashboards → Bronnen** een **JavaScript-module** toe met deze URL.

   ```text
   /sunis-assets/sunis-card.js
   ```

4. Voeg in je dashboard een handmatige kaart toe. Gebruik bij voorkeur de volledige breedte van een sectie.

   ```yaml
   type: custom:sunis-card
   ```

Voor een complete voorbeeldweergave met bestaande weerkaarten, neerslag en binnenklimaat kun je het [Lovelace-voorbeeld](examples/lovelace.yaml) overnemen. De voorbeeldentiteiten pas je aan je installatie aan.

## Wat doet Sunis met een besluit?

| Modus | Werking |
| --- | --- |
| Schaduw | Berekent, vergelijkt en logt. Optioneel ontvang je meldingen met een link naar het dashboard. Sunis stuurt in deze modus geen verzoek naar de motor. |
| Automatisch | Stuurt het scherm aan en toont apart of het motorverzoek is verzonden en de stand later is gemeld. Je kunt tijdelijke schaduw kiezen of het scherm vandaag ingetrokken houden. |
| Gepauzeerd | Pauzeert comfortbediening. Sunis mag bij weeralarm of ontbrekende weerdata nog intrekken. |

Sensorupdates en een minuutcontrole houden de beoordeling actueel, ook op begin- en eindtijden en bij het verlopen van wachttijden. Een weeralarm vraagt direct om intrekken en blokkeert uitschuiven. Na het alarm volgt een instelbare periode met rustig weer. De comfortregeling gebruikt afzonderlijke instralingsgrenzen om wisselen bij wolken te beperken.

Windgrenzen zijn instellingen voor het scherm dat je zelf gebruikt. Raadpleeg de fabrikant voor de waarden en gebruik fysieke windbeveiliging waar die bij het scherm hoort. De door Home Assistant gemelde stand kan bij draadloze RTS-bediening een schatting zijn. Test de signalen van je afstandsbediening en eventuele windsensor bij de overstap.

## Overstappen van Sunscreen

1. Voeg Sunis toe met **Kopieer bestaande Sunscreen-instellingen** aan. Sunis leest bekende helpers voor tijden, seizoen, grenzen, hysterese en de helperduur van de timer. Kies je entiteiten in de wizard. Controleer de waarden onder Instellingen. Als je oude script de timerduur overschrijft, vul je die gewenste effectieve duur in.
2. Laat de bestaande automatisering de motor regelen terwijl Sunis in **Schaduw** draait. Vergelijk in het logboek vooral wind en regen, eindtijd en dagen met wisselende bewolking. Controleer het gedrag van de cover vóór de omschakeling.
3. Vul desgewenst je mobiele meldactie en bestaande Google Sheets-configuratie in. Kies exportinterval **1** voor de oude minuutregistratie. Bij **0** wordt alleen bij een gewijzigd besluit of motoractie geëxporteerd.
4. Schakel de oude automatisering uit en kies dan **Automatisch** in Sunis. Zet bij terugkeer naar Sunscreen eerst Sunis op **Schaduw** en zet daarna de oude automatisering weer aan.

| Sunscreen | Sunis |
| --- | --- |
| Helpers, zichtbare criteria en minuutcontrole | Instellingen per criterium, beslisflow, bronupdates en minuutcontrole. |
| Wind, regen, temperatuur, instraling, azimut, elevatie, maanden en tijd | Dezelfde criteria, plus optionele windvlagen, UV en controle op bruikbare weerdata. |
| Gewenste stand, schermstand en timer | Gewenste stand, gemelde coverstand, motorverzoek en resterende wachttijd. |
| Simulatie, handmatige modus en meldingen | Schaduwmodus, pauze, tijdelijke handmatige keuzes en optionele mobiele meldingen. |
| Google Sheets | Bestaande Sheets-configuratie, met metingen, grenswaarden, criteria en redenen per rij. |
| Weer, zon, neerslag en klimaatkaarten | Sunis-metingen aangevuld met de optionele Lovelace-kaarten uit het voorbeeld. |

## Ontwikkeling

De beslisfunctie gebruikt geen Home Assistant-services. De runtime levert metingen en voert besluiten uit. De Lovelace-kaart vraagt dezelfde beslisfunctie om een vergelijking van twee configuraties. Instellingen en wijzigingen van modus zijn voor Home Assistant-beheerders.

```bash
python -m pip install homeassistant==2026.12.1
python -m unittest discover -s tests -v
node --check custom_components/sunis/www/sunis-card.js
```

De tests draaien met Python 3.14 en gebruiken een geïsoleerde Home Assistant met gesimuleerde sensoren en coveracties. Ze testen onder meer migratie, weeralarm tijdens handmatige bediening, schaduwmodus, conceptinstellingen, export en WebSocket-rechten.
