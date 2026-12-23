# Kola styling guide

> **How this app applies the guide (read first).** This guide was supplied with the
> Kola brand and is kept as written (in Dutch). The app does **not** import
> `kola-theme.css` and the token classes it describes (`bg-surface`, `text-ink-muted`,
> `bg-brand` …) are **not enabled**. Instead, `scaffold/static/css/tailwind.css`
> redefines the standard Tailwind palettes with Kola colours, so existing classes such as
> `bg-primary-600` or `text-slate-400` render in Kola colours. The Tailwind
> instructions below therefore do not apply as written. Fonts live in
> `scaffold/static/fonts/` and logos in `scaffold/static/brand/`. See
> [ui_styleguide.md](ui_styleguide.md#kola-brand) for the mapping.

Hoe de app eruitziet: tekst, koppen, knoppen, velden, kleur en vorm.

## Uitgangspunten

- **Oranje is voor de actie.** Eén primaire knop per scherm. De rest blijft rustig.
- **Witte vlakken op een lichtlila pagina**, met dunne lijnen en weinig schaduw.
- **Nooit alleen kleur.** Een melding of status heeft altijd een woord erbij.

## Tailwind gebruiken

De guide gaat uit van **Tailwind CSS v4**. Zet `kola-theme.css` en de map `fonts` naast je hoofd-css:

```css
@import "tailwindcss";
@import "./kola-theme.css";
```

- Elke kleurtoken is een class: `bg-surface`, `text-ink-muted`, `border-line`, `bg-brand`.
- De standaardkleuren van Tailwind staan uit. `bg-red-500` doet dus niets, zodat er geen losse kleuren insluipen.
- Afstanden zijn de gewone Tailwind-stappen van 4 px. Gebruik vooral `2`, `4`, `6` en `8`.
- Donker thema: zet `data-theme="dark"` op `<html>`. De tokens wisselen zelf, dus je hebt zelden een `dark:`-class nodig.
- Geen losse waarden zoals `bg-[#E8762B]` of `p-[13px]`.

## Kleur

| Rol | Class | Waarvoor |
| --- | --- | --- |
| Pagina | `bg-page` | Achtergrond van de app |
| Vlak | `bg-surface` | Kaarten en formulieren |
| Rustig vlak | `bg-surface-muted` | Hover, uitgeschakeld |
| Tekst | `text-ink` | Koppen en lopende tekst |
| Bijtekst | `text-ink-muted` | Toelichting, metadata |
| Lijn | `border-line` | Scheiding, alleen decoratief |
| Veldrand | `border-line-strong` | Randen van invoervelden en knoppen |
| Actie | `bg-brand text-on-brand` | De primaire knop |
| Link | `text-link` | Oranje als tekstkleur |

**Zet geen witte tekst op `brand`.** Dat haalt het minimale contrast niet. Gebruik `text-on-brand`, donkerbruin. Oranje tekst op wit is altijd `text-link`.

### Meldingen

| Soort | Classes |
| --- | --- |
| Info | `bg-info-soft text-info` |
| Gelukt | `bg-success-soft text-success` |
| Let op | `bg-warning-soft text-warning` |
| Fout | `bg-danger-soft text-danger` |

## Typografie

- **Space Grotesk** (`font-display`) voor koppen. Het sluit aan op de ronde letters van het logo.
- **Inter** (`font-sans`) voor al het andere.
- Lopende tekst is `text-body`. `text-small` is voor labels, knoppen en hulptekst, `text-caption` alleen voor metadata.
- Regels tekst worden niet breder dan `max-w-prose`.

Host de fonts zelf vanuit de map `fonts`. Dan gaat er geen verzoek naar een externe fontserver.

## Vorm

- `rounded-sm` voor badges, `rounded-md` voor knoppen en velden, `rounded-lg` voor kaarten.
- Een kaart heeft een lijn en geen schaduw. `shadow-raised` is voor wat echt boven de pagina zweeft: menu's en dialogen.
- Klikbare elementen zijn minimaal 44 px hoog: `min-h-11`.

## Logo

- Gebruik `kola-logo` op licht en `kola-logo-donker` op donker.
- Houd rondom vrije ruimte ter grootte van een halve o.
- Niet smaller dan 80 px. Gebruik daaronder het icoon.
- Niet herkleuren, draaien of een schaduw geven. In één kleur gebruik je de mono-versie.

## Iconen

Kola heeft geen eigen iconenset. Advies: Lucide, lijndikte 2, 20 px. Een icoon staat naast een woord. Staat het toch alleen, geef de knop dan een `aria-label`.

## Tekst in de app

- Spreek de gebruiker aan met je.
- Een knop zegt wat er gebeurt: "Wijzigingen opslaan", niet "OK".
- Een foutmelding zegt wat er mis is en wat je doet: "Kies een team om verder te gaan."

## Toegankelijkheid

- Tekst heeft minimaal 4,5:1 contrast, randen van velden en de focusring minimaal 3:1. De tokens halen dat in beide thema's, op `page`, `surface` en `surface-muted`.
- De focusring staat standaard aan. Haal hem nooit weg.
- Elk veld heeft een zichtbaar label. Een placeholder is geen label.
- Animaties stoppen als iemand minder beweging heeft ingesteld.

## Componenten

### Heading

Koppen in vier maten.

- Eén `h1` per pagina. Sla geen niveau over.
- `text-display` is alleen voor een welkomst- of inlogscherm.
- Alleen de eerste letter is een hoofdletter, zonder punt aan het eind.

```html
<div class="grid gap-4 text-ink">
  <p class="font-display text-display font-medium">Welkom bij Kola</p>
  <h1 class="font-display text-h1 font-medium">Titel van een pagina</h1>
  <h2 class="font-display text-h2 font-medium">Titel van een blok</h2>
  <h3 class="font-display text-h3 font-medium">Titel binnen een blok</h3>
</div>
```

### Text

Lopende tekst, kleine tekst, links en lijsten.

- Lopende tekst wordt niet breder dan `max-w-prose`.
- Een link in de tekst is altijd onderstreept en zegt waar je heen gaat, niet "klik hier".
- Maak hooguit een paar woorden vet.

```html
<div class="grid max-w-prose gap-4 text-body text-ink">
  <p>Lopende tekst is rustig en goed leesbaar. Gebruik <strong class="font-semibold">vet</strong> spaarzaam en maak een <a href="#" class="text-link underline underline-offset-4 hover:decoration-2">link herkenbaar</a>.</p>
  <ul class="list-disc space-y-1 pl-6">
    <li>Eén gedachte per punt</li>
    <li>Kort en in dezelfde vorm</li>
  </ul>
  <p class="text-small text-ink-muted">Kleine tekst voor toelichting en hulptekst.</p>
  <p class="text-caption text-ink-muted">Laatst gewijzigd: vandaag</p>
</div>
```

### PageHeader

Kop van een pagina met titel, inleiding en hoofdactie.

- De titel is de `h1` van de pagina.
- De inleiding is hooguit twee regels.
- Rechts staat maximaal één primaire knop.

```html
<header class="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-6">
  <div class="max-w-prose">
    <h1 class="font-display text-h1 font-medium text-ink">Titel van een pagina</h1>
    <p class="mt-2 text-body text-ink-muted">Een korte inleiding die zegt wat je hier kunt doen.</p>
  </div>
  <button class="inline-flex min-h-11 items-center justify-center rounded-md px-4 text-small font-semibold bg-brand text-on-brand hover:bg-brand-hover">Nieuw toevoegen</button>
</header>
```

### Button

Knop voor een actie. Gebruik één primaire knop per scherm.

- Primair voor de hoofdactie, secundair voor het alternatief, tekstknop voor annuleren.
- Verwijderen krijgt de gevaarknop en altijd een bevestiging.
- De tekst zegt wat er gebeurt: "Wijzigingen opslaan", niet "OK".

```html
<div class="flex flex-wrap gap-4">
  <button class="inline-flex min-h-11 items-center justify-center rounded-md px-4 text-small font-semibold bg-brand text-on-brand hover:bg-brand-hover">Opslaan</button>
  <button class="inline-flex min-h-11 items-center justify-center rounded-md px-4 text-small font-semibold border border-line-strong bg-surface text-ink hover:bg-surface-muted">Bewerken</button>
  <button class="inline-flex min-h-11 items-center justify-center rounded-md px-4 text-small font-semibold text-ink hover:bg-surface-muted">Annuleren</button>
  <button class="inline-flex min-h-11 items-center justify-center rounded-md px-4 text-small font-semibold border border-danger bg-surface text-danger hover:bg-danger-soft">Verwijderen</button>
  <button disabled class="inline-flex min-h-11 items-center justify-center rounded-md px-4 text-small font-semibold cursor-not-allowed bg-surface-muted text-ink-muted">Niet beschikbaar</button>
</div>
```

### Field

Invoerveld, keuzelijst, tekstvak en selectievakje.

- Het label staat altijd boven het veld.
- Koppel hulptekst en fout met `aria-describedby`; zet bij een fout ook `aria-invalid`.
- De foutmelding zegt wat je moet doen.

```html
<div class="grid gap-6 sm:grid-cols-2">
  <div>
    <label for="naam" class="text-small font-semibold text-ink">Naam</label>
    <input id="naam" aria-describedby="naam-hulp" class="mt-2 block min-h-11 w-full rounded-md border bg-surface px-3 text-body text-ink border-line-strong">
    <p id="naam-hulp" class="mt-2 text-small text-ink-muted">Zoals anderen hem terugzien.</p>
  </div>
  <div>
    <label for="team" class="text-small font-semibold text-ink">Team</label>
    <select id="team" aria-invalid="true" aria-describedby="team-fout" class="mt-2 block min-h-11 w-full rounded-md border bg-surface px-3 text-body text-ink border-danger"><option>Kies een team</option></select>
    <p id="team-fout" class="mt-2 text-small font-medium text-danger">Kies een team om verder te gaan.</p>
  </div>
  <div>
    <label for="notitie" class="text-small font-semibold text-ink">Toelichting</label>
    <textarea id="notitie" rows="3" class="mt-2 block min-h-11 w-full rounded-md border bg-surface px-3 text-body text-ink border-line-strong py-2"></textarea>
  </div>
  <label class="flex min-h-11 items-center gap-3 self-start text-body text-ink sm:mt-6"><input type="checkbox" checked class="size-5 accent-focus"> Stuur mij een bericht</label>
</div>
```

### Badge

Klein label voor een status.

- Eén of twee woorden, zonder punt.
- De kleur ondersteunt het woord en vervangt het nooit.

```html
<div class="flex flex-wrap gap-2">
  <span class="inline-flex items-center rounded-sm bg-info-soft px-2 py-1 text-caption font-semibold text-info">Info</span>
  <span class="inline-flex items-center rounded-sm bg-success-soft px-2 py-1 text-caption font-semibold text-success">Gelukt</span>
  <span class="inline-flex items-center rounded-sm bg-warning-soft px-2 py-1 text-caption font-semibold text-warning">Let op</span>
  <span class="inline-flex items-center rounded-sm bg-danger-soft px-2 py-1 text-caption font-semibold text-danger">Fout</span>
</div>
```

### Alert

Melding in de pagina over iets wat aandacht vraagt.

- Eén melding per onderwerp, boven de inhoud waar hij over gaat.
- Gebruik `role="alert"` alleen voor fouten die net ontstaan.

```html
<div class="grid gap-4">
  <div role="status" class="rounded-md bg-info-soft p-4 text-info">
    <p class="text-small font-semibold">Goed om te weten</p>
    <p class="mt-1 text-small">Je wijzigingen worden automatisch bewaard.</p>
  </div>
  <div role="status" class="rounded-md bg-success-soft p-4 text-success">
    <p class="text-small font-semibold">Opgeslagen</p>
    <p class="mt-1 text-small">Je wijzigingen staan erin.</p>
  </div>
  <div role="status" class="rounded-md bg-warning-soft p-4 text-warning">
    <p class="text-small font-semibold">Let op</p>
    <p class="mt-1 text-small">Je sessie verloopt bijna.</p>
  </div>
  <div role="alert" class="rounded-md bg-danger-soft p-4 text-danger">
    <p class="text-small font-semibold">Opslaan is niet gelukt</p>
    <p class="mt-1 text-small">Controleer je verbinding en probeer het opnieuw.</p>
  </div>
</div>
```

### Navigation

Hoofdmenu boven aan de app.

- Het actieve item heeft `aria-current="page"` en een lila vlak.
- Maximaal zes items.

```html
<nav aria-label="Hoofdmenu" class="flex flex-wrap gap-1 rounded-lg border border-line bg-surface p-2">
  <a href="#" aria-current="page" class="inline-flex min-h-11 items-center rounded-md px-4 text-small font-medium text-ink hover:bg-surface-muted aria-[current=page]:bg-lila">Overzicht</a>
  <a href="#" class="inline-flex min-h-11 items-center rounded-md px-4 text-small font-medium text-ink hover:bg-surface-muted aria-[current=page]:bg-lila">Documenten</a>
  <a href="#" class="inline-flex min-h-11 items-center rounded-md px-4 text-small font-medium text-ink hover:bg-surface-muted aria-[current=page]:bg-lila">Team</a>
  <a href="#" class="inline-flex min-h-11 items-center rounded-md px-4 text-small font-medium text-ink hover:bg-surface-muted aria-[current=page]:bg-lila">Instellingen</a>
</nav>
```
