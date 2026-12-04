# Branding — The Alcove

`rebrand_alcove.py` is the single source of truth for the Alcove branding on
top of Project NOMAD (Crosstalk Solutions). It is idempotent: run it any
number of times, and it only touches files whose upstream text is still
present. The branding lives in generated, re-appliable edits so upstream
updates merge cleanly.

Run it from the repository root:

```bash
python3 branding/rebrand_alcove.py --src .
```

Inside the repo the assets already live in `admin/public/`; no `--assets`
directory is needed.

## What it does

1. Product names: "Project NOMAD" becomes "The Alcove", "NOMAD Score" becomes
   "Alcove Score", and remaining standalone NOMAD in UI copy is renamed.
   `NOMAD.md`, `NOMAD_STORAGE_PATH` and other code identifiers are preserved,
   as is the Crosstalk Solutions attribution on the legal page.
2. Section-aware palette rewrite in `admin/inertia/css/app.css`: the light
   `@theme` block and the dark-mode/MapLibre-popup sections are mapped
   separately (they share hex literals with different targets). The dark
   theme additionally gets the tileable background.
3. Map components and the app shell: hardcoded desert colors become the
   violet accents; the marker pin becomes brass.
4. Asset references:
   - Hero mark (home page, large slot): `the_alcove_banner_cyber_arm_raised_fist.svg`
   - Small mark (sidebar, compact header, chat) and SVG favicon: `the_alcove_banner_hammer_sickle.svg`
   - Fading splash on page load: `the_alcove_splash_orbit_mat_pcb.png`
   - Dark-theme page background: `the_alcove_tileable_background.svg`

The script handles both a pristine upstream tree (after syncing `main` from
upstream) and the earlier partial rebrand that used `alcove-primary.svg`.

## Palette

- Wine `#5b1727` main banner, `#6b2438` faint linework on dark backgrounds
- Deep plum `#2d1648` niche, `#3a1c5c` dial, `#1b1020` dark UI background
- Violet accent `#4a2570` leaves, `#4b2f66` constellations
- Brass `#cfa75f` gear, rules, stars and marker pin
- Cream `#f2e4b7` titles and dark-mode primary text

Upstream families map: desert-green to wine, desert-orange to violet,
desert-tan to brass, desert-olive to plum, desert-stone to plum-gray. The red
family and semantic surface tokens stay upstream.

## Maintenance cycle

```bash
git fetch upstream
git checkout main
git merge upstream/main
git push origin main

git checkout rebrand/the-alcove
git rebase main
# On branding conflicts: take the upstream side, finish the rebase, regenerate.
git checkout --theirs admin/inertia/css/app.css   # example
git add -A; git rebase --continue
python3 branding/rebrand_alcove.py --src .
git add -A; git commit -m "re-apply Alcove rebrand on upstream <version>"
git push --force-with-lease origin rebrand/the-alcove
```

Deployment (catch-serf) builds `rebrand/the-alcove` directly; see
`install/cachyos/setup-cachyos.sh`.
