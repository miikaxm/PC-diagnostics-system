# PC Diagnostics

PC Diagnostics on Debian 13 -Linuxissa toimiva tietokoneen laitteiston
diagnostiikkaohjelma. Se on tarkoitettu käytettäväksi tietokoneeseen
liitettävältä käynnistettävältä USB-SSD-levyltä. Ohjelmaa käytetään
paikallisessa verkkoselaimessa.

Ohjelma kerää tietoja testattavasta tietokoneesta, suorittaa käyttäjän
valitsemat tarkistukset ja tallentaa tulokset paikallisesti. Se muodostaa
testituloksista diagnoosiyhteenvedon ja ladattavan PDF-raportin.

## Ominaisuudet

- Tietokoneen, emolevyn, BIOSin, suorittimen, muistin, näytönohjaimen,
  tallennuslaitteiden, verkkoliitäntöjen ja akun tietojen kerääminen
- Valittavat tallennuslevyn SMART-, CPU-kuormitus-, RAM-muisti-,
  lämpötila-, GPU-kuormitus- ja akun kuntotestit
- Testien etenemisen ja tulosten tarkastelu selaimessa
- Testikertojen paikallinen historia, diagnoosihavainnot ja PDF-raportit
- Testitulosten tallentaminen projektin `data/`-kansioon ja SQLite-tietokantaan

Testien mittaustulokset riippuvat tietokoneen laitteistosta, Linux-ytimestä,
ajureista ja asennetuista apuohjelmista. Tulos `UNKNOWN` tai mittaustietojen
puuttuminen ei yksinään tarkoita laitevikaa.

## Valmiin diagnostiikkalevyn käynnistäminen

Tähän käyttöön valmistellulla USB-SSD-levyllä Debian 13, sovellus ja
automaattinen käynnistys on jo määritetty. Tavallista käyttöä varten
sovellusta ei tarvitse asentaa tai käynnistää komentoriviltä.

1. Liitä diagnostiikkalevy testattavaan tietokoneeseen.
2. Käynnistä tietokone ja valitse USB-SSD käynnistyslaitteeksi tietokoneen
   UEFI/BIOS-käynnistysvalikosta. Valikon avausnäppäin riippuu tietokoneesta.
3. Odota, että Debian käynnistyy. Sovellus ja selainkäyttöliittymä avautuvat
   automaattisesti.
4. Suorita tarkistukset alla olevan [käyttöohjeen](#käyttöohje) mukaan.

Jos tietokone ei käynnisty levyltä, tarkista UEFI/BIOS-käynnistysvalikosta,
että valittuna on oikea USB-SSD. Automaattisen käynnistyksen vianmääritystä
varten katso myös [manuaalinen käynnistys](#manuaalinen-kaynnistys).

### Testien valinnaiset järjestelmätyökalut

Valmiilla diagnostiikkalevyllä tarvittavat järjestelmätyökalut on tarkoitus
olla asennettu valmiiksi. Alla oleva luettelo kertoo, mitä eri testit
tarvitsevat; kaikki työkalut eivät ole tarpeen jokaisessa tarkistuksessa.

| Testi tai tieto | Tarvittava ohjelma / rajapinta |
| --- | --- |
| Levyn SMART-tiedot | `smartctl` (`smartmontools`-paketti) |
| CPU-kuormitus | `stress-ng` |
| RAM-muistitesti | `memtester` ja pääkäyttäjän oikeudet |
| Lämpötilat | `sensors` (`lm-sensors`-paketti) ja tuetut anturit |
| GPU:n 3D-kuormitus | `glmark2`-versio, joka vastaa käytössä olevaa X11- tai Wayland-istuntoa |
| GPU-muistitesti | `memtest_vulkan` ja toimiva Vulkan-ajuri; testi käynnistyy GPU-testin yhteydessä |
| Grafiikkalaitteiden tunnistus | `lspci` (`pciutils`-paketti) |

Debianin `lsblk`- ja `findmnt`-komennot tarvitaan SMART-levyjen tunnistamiseen;
ne kuuluvat tavalliseen Debian-järjestelmään. GPU-testi vaatii aktiivisen
graafisen työpöytäistunnon, eikä toimi pelkässä tekstikonsolissa tai
SSH-istunnossa ilman näyttöpalvelinta. `memtest_vulkan` ei välttämättä sisälly
Debianin oletusasennukseen. Jos se puuttuu, GPU-testin muistitarkistus ei anna
hyväksyttyä tulosta.

## Manuaalinen käyttöönotto ja ylläpito

Seuraavat asennusohjeet on tarkoitettu diagnostiikkalevyn ylläpitoon tai
ympäristön rakentamiseen uudelleen. Valmiin levyn tavallisessa käytössä
niitä ei tarvitse suorittaa.

Asenna Debian 13:een Python ja haluamasi testien järjestelmätyökalut:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip \
  smartmontools stress-ng memtester lm-sensors glmark2 pciutils
```

Työkalupaketteja ei tarvita kaikkien testien suorittamiseen. Jos haluat
esimerkiksi vain akun tai laitteiston perustietojen tarkistuksen, voit
jättää tarpeettomat testityökalut asentamatta.

Siirry sovelluksen hakemistoon ja luo Python-virtuaaliympäristö:

```bash
cd /polku/PC-diagnostics-system
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Projektihakemiston tulee olla kirjoitettavissa ja sijaita pysyvällä
tallennusosiolla. Sovelluksen tiedostot sekä `data/`-kansioon kirjoitetut
tulokset voivat kadota, jos käynnistysympäristö on väliaikainen tai
muutokset eivät säily käynnistysten välillä.

<a id="manuaalinen-kaynnistys"></a>

## Manuaalinen käynnistys

Jos automaattinen käynnistys ei toimi tai käynnistät sovellusta ylläpitoa
varten, siirry projektin juurihakemistoon ja käynnistä selainkäyttöliittymä:

```bash
.venv/bin/python -m webapp.app
```

Avaa tarvittaessa samalla tietokoneella selain ja siirry osoitteeseen:

```text
http://127.0.0.1:5000
```

Palvelin kuuntelee vain paikallista osoitetta `127.0.0.1`, joten
käyttöliittymä ei ole tarkoitettu käytettäväksi toiselta tietokoneelta.
Lopeta palvelin painamalla pääteikkunassa `Ctrl+C`.

RAM-muistitesti edellyttää pääkäyttäjän oikeuksia. SMART-tietojen lukemiseen
voi myös tarvita niitä. Jos käynnistät sovelluksen pääkäyttäjänä, tee se vain
luotetulla koneella ja pidä palvelin paikallisena:

```bash
sudo .venv/bin/python -m webapp.app
```

Pääkäyttäjänä käynnistetty sovellus toimii järjestelmänvalvojan oikeuksilla.
GPU-kuormitustesti tarvitsee lisäksi yhteyden aktiiviseen työpöytäistuntoon;
korotetuilla oikeuksilla käynnistettäessä näyttöistunnon käyttöoikeudet tai
ympäristömuuttujat voivat estää GPU-testin suorittamisen. Jos näyttöyhteys ei
toimi, suorita GPU-testi työpöytäistunnon käyttäjälle sopivalla tavalla tai
jätä testi valitsematta.

## Käyttöohje

1. Käyttöliittymä avautuu automaattisesti käynnistyksen jälkeen. Jos se ei
   avaudu, katso [manuaalinen käynnistys](#manuaalinen-kaynnistys).
2. Tarkista käyttöliittymässä näkyvät testattavan tietokoneen tiedot.
   Osa tiedoista voi puuttua, jos laite tai käyttöjärjestelmä ei tarjoa niitä.
3. Valitse haluamasi testit. **Valitse kaikki** valitsee kaikki testit;
   **Tyhjennä valinnat** poistaa valinnat.
4. Jos valitset SMART-testin, valitse testattava levy tai kaikki
   valittavissa olevat levyt.
5. Säädä tarvittaessa testin asetuksia:
   - CPU-kuormitustesti: 1–30 minuuttia (oletus 5)
   - GPU-kuormitustesti: 1–30 minuuttia (oletus 5)
   - RAM-muistitesti: 1–4 kierrosta (oletus 4); muistimäärän voi jättää
     automaattiseksi tai valita puolen GiB:n välein. Valittua määrää
     rajoitetaan käytettävissä olevan muistin turvallisuusrajojen mukaan.
6. Paina **Käynnistä testit** ja seuraa etenemistä sekä testikohtaisia tuloksia.
   Testit suoritetaan peräkkäin. RAM- ja GPU-testit voivat kestää pitkään.
7. Tarkastele aiempia testikertoja sivun alaosan historiasta. Avaa testikerran
   tarkemmat tiedot, lataa PDF-raportti tai poista testikerta historiasta.

GPU-kuormitustestin valittu kesto koskee 3D-kuormitusta. Sen yhteydessä
suoritetaan lisäksi GPU-muistitesti, jonka enimmäiskesto on kuusi minuuttia.
Siksi GPU-testikokonaisuus voi kestää valittua kuormitusaikaa pidempään.

### SMART-testin levyrajaukset

SMART-levyvalinta jättää sovelluksen Debian-käynnistyslevyn ja USB-liitännällä
tunnistetut levyt pois. Näin käynnistys- ja sovelluslevyä ei tarjota
testattavaksi. Tämä tarkoittaa, ettei sovelluksen käynnistämiseen käytettyä
USB-SSD-levyä voi valita SMART-testin kohteeksi. Jos järjestelmä ei pysty
tunnistamaan käynnistyslevyä turvallisesti, levyvalinta voidaan estää.

## Tulosten tulkinta

Testien tilat tarkoittavat:

- `PASS`: testi valmistui eikä siinä havaittu ohjelman määrittelemiä ongelmia.
- `WARNING`: testi havaitsi poikkeaman tai sen suoritus jäi osittaiseksi.
- `FAIL`: testi havaitsi määritellyn virheen tai vakavan poikkeaman.
- `UNKNOWN`: testin tulosta ei voitu määrittää luotettavasti, esimerkiksi
  puuttuvan työkalun, käyttöoikeuden tai mittaustiedon vuoksi.

Automaattinen diagnoosi kokoaa testituloksista mahdollisia syitä ja
jatkotoimenpidesuosituksia. Se ei korvaa laitteiston valmistajan
diagnostiikkaa, ammattilaisen arviota eikä tärkeiden tietojen varmuuskopiointia.

## Tallennus ja yksityisyys

Tulokset tallennetaan paikallisesti sovellushakemiston `data/`-kansioon:

- `pc_diagnostics.db`: testihistoria, laitteistotiedot ja diagnoosit SQLite-tietokannassa
- `test_results_<tunniste>.json`: yksittäisen web-käyttöliittymän testiajon JSON-tulokset
- `hardware_info.json`: laitteistotiedot, kun tiedot tallennetaan komentoriviohjelman kautta

PDF-raportti luodaan testihistoriasta pyydettäessä. Historian **Poista**-toiminto
poistaa testikerran tietokannasta; se ei poista vastaavaa JSON-tiedostoa
`data/`-kansiosta. Projektin `.gitignore` jättää `data/`-tulokset versionhallinnan
ulkopuolelle.

## Projektin rakenne

```text
engine/                 Tietokanta, laitteistotiedot, diagnoosi ja PDF-raportit
tests/                  SMART-, CPU-, RAM-, lämpötila-, GPU- ja akkutestit
webapp/                 Flask-palvelin sekä selainkäyttöliittymä
data/                   Paikalliset tietokannat ja testitulokset
main.py                 Komentorivin käynnistyspiste
requirements.txt        Python-riippuvuudet
```
