#!/usr/bin/env python3
"""
rebrand_alcove.py — idempotent rebrand of Project NOMAD (Crosstalk Solutions)
into "The Alcove" with Dave M.'s palette and custom assets.

Safe to run any number of times: every edit only fires when the original
upstream text is still present. A second run reports nothing to do.

Repo mode (assets already committed under admin/public/):
    python3 branding/rebrand_alcove.py --src .

Kit mode (assets in an external directory):
    python3 rebrand_alcove.py --src /opt/the-alcove/src --assets ./assets

Scope (deliberately narrow, so upstream updates keep merging cleanly):
  * Product-name strings in the web UI and image labels.
  * Section-aware palette rewrite in admin/inertia/css/app.css:
    the light @theme block and the dark-mode/MapLibre-popup sections share
    hex literals with different targets, so they are mapped separately.
  * Hardcoded colors in the map components and app shell.
  * The <img>/<link> references to the Alcove assets.

Environment-variable names (NOMAD_STORAGE_PATH, NOMAD_API_URL, ...) and the
NOMAD.md feature keep their upstream names: they are code, not branding.
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Palette mapping (upstream desert family -> Alcove family)
# ---------------------------------------------------------------------------
# wine  #5b1727 main banner, #6b2438 faint linework on dark
# plum  #2d1648 niche, #3a1c5c dial, #1b1020 dark UI background
# violet #4a2570 leaves, #4b2f66 constellations
# brass #cfa75f gear/rules/stars, cream #f2e4b7 title

LIGHT_MAP = [
    # desert-sand -> warm parchment (light page background)
    ("#f7eedc", "#f5eedd"),
    # green -> wine
    ("#2a2a15", "#40111f"),
    ("#353518", "#4a1421"),
    ("#424420", "#5b1727"),
    ("#babaaa", "#d9c9a6"),
    ("#d4d4c8", "#e6dcc0"),
    # orange -> violet
    ("#8a3d0f", "#3a1c5c"),
    ("#a84a12", "#4a2570"),
    ("#c85815", "#4b2f66"),
    ("#e69556", "#5d3b80"),
    # tan -> brass
    ("#6b5d4f", "#a8874a"),
    ("#8b7355", "#cfa75f"),
    ("#a8927a", "#dcb87a"),
    ("#c9b99f", "#e9cfa0"),
    # olive -> plum
    ("#5a5c3a", "#1b1020"),
    ("#6d7042", "#2d1648"),
    ("#858a55", "#3a1c5c"),
    ("#a5ab7d", "#4a2570"),
    # stone -> plum-gray
    ("#5c5c54", "#2a2438"),
    ("#75756a", "#3b3350"),
    ("#8f8f82", "#4d4468"),
    ("#afafa5", "#5f5578"),
    # red family stays (semantic error color), as do the semantic surface tokens
]

DARK_MAP = [
    # backgrounds
    ("#1c1b16", "#9e7731"),  # sand dark -> bronze sand UI background
    ("#2a2918", "#241831"),  # white dark / popup bg -> plum-tinted surface
    ("#353420", "#2d1f3f"),  # popup input bg / surface-secondary
    ("#3d3c2a", "#352549"),  # surface-elevated
    # text
    ("#f7eedc", "#f2e4b7"),  # primary text -> cream
    ("#e8dfc8", "#e6d5a8"),
    # green accent (buttons) -> wine
    ("#525530", "#6b2438"),
    ("#babaaa", "#d9c9a6"),
    ("#3a3c24", "#421022"),
    ("#2d2e1c", "#38101d"),
    ("#474a28", "#7d2f44"),
    # orange -> violet (lightened for dark surfaces)
    ("#c85815", "#5d3b80"),
    ("#e69556", "#6a4a95"),
    ("#f0b87a", "#7a5aa8"),
    # tan -> brass (lightened)
    ("#c9b99f", "#dcb87a"),
    ("#a8927a", "#d0b273"),
    ("#8b7355", "#c2a45f"),
    ("#6b5d4f", "#b0954f"),
    # olive -> plum (lightened)
    ("#a5ab7d", "#8a63b8"),
    ("#858a55", "#6a4a95"),
    ("#6d7042", "#5d3b80"),
    ("#5a5c3a", "#4b2f66"),
    # stone -> plum-gray (lightened)
    ("#afafa5", "#a99bbd"),
    ("#8f8f82", "#8a7aa0"),
    ("#75756a", "#7b6d98"),
    ("#5c5c54", "#6a5c85"),
    # borders
    ("#424420", "#3a1c5c"),
]

# Map components / app shell hardcoded colors (violet accents + brass pin)
MAP_HEX_MAP = [
    ("#424420", "#4a2570"),
    ("#525530", "#5d3b80"),
    ("#a84a12", "#cfa75f"),
]

# Files that carry the map/app hardcoded colors
MAP_COLOR_FILES = [
    "admin/inertia/components/maps/IconSelectorPopover.tsx",
    "admin/inertia/components/maps/MapMarkerFormPopup.tsx",
    "admin/inertia/components/maps/MarkerPanel.tsx",
    "admin/inertia/components/maps/MarkerPin.tsx",
    "admin/inertia/components/maps/ScaleUnitSelector.tsx",
    "admin/inertia/components/maps/ViewMapMarkerPopup.tsx",
    "admin/inertia/hooks/useMapMarkers.ts",
    "admin/inertia/app/app.tsx",
]

# UI files where the product name appears in user-visible strings
NAME_FILES = [
    "admin/inertia/app/app.tsx",
    "admin/resources/views/inertia_layout.edge",
    "admin/inertia/layouts/AppLayout.tsx",
    "admin/inertia/components/StyledSidebar.tsx",
    "admin/inertia/components/Footer.tsx",
    "admin/inertia/pages/home.tsx",
    "admin/inertia/pages/settings/legal.tsx",
    "admin/inertia/pages/settings/support.tsx",
    "admin/inertia/lib/benchmarkScore.ts",
    "admin/inertia/components/benchmark/ScoreReveal.tsx",
    "Dockerfile",
]

# Asset filenames as committed under admin/public/ in this repository.
ASSET_BANNER = "the_alcove_banner_cyber_arm_raised_fist.svg"
ASSET_MARK = "the_alcove_banner_hammer_sickle.svg"
ASSET_SPLASH = "the_alcove_splash_orbit_mat_pcb.png"
ASSET_BACKGROUND = "the_alcove_tileable_background.svg"
ASSETS = [ASSET_BANNER, ASSET_MARK, ASSET_SPLASH, ASSET_BACKGROUND]

# ---------------------------------------------------------------------------
# Exact-block replacements (must run BEFORE the generic name rules, because
# the blocks contain the old alt text "Project NOMAD Logo")
# ---------------------------------------------------------------------------
BLOCKS = [
    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''        <img
          src="/nomad-primary.svg"
          alt="Project NOMAD Logo"
          className={compact ? 'h-12 w-12 object-contain' : 'h-40 w-40 object-contain'}
        />''',
        f'''        <img
          src={{compact ? '/{ASSET_MARK}' : '/{ASSET_BANNER}'}}
          alt="The Alcove"
          className={{compact ? 'h-12 w-12 object-contain' : 'h-[240px] w-auto max-w-full object-contain'}}
        />''',
    ),

    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''          compact ? 'gap-3 p-3 flex-row' : 'gap-2 p-2 flex-col'
''',
        '''          compact ? 'gap-3 p-3 flex-row' : 'flex-col py-[5px]'
''',
    ),
    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''        <h1
          className={classNames(
            'font-bold text-desert-green',
            compact ? 'text-2xl' : 'text-5xl'
          )}
        >
          Command Center
        </h1>''',
        '''        {compact && (
          <h1 className="font-bold text-desert-green text-2xl">Command Center</h1>
        )}''',
    ),

    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''      <hr className={
        classNames(
          "text-desert-green font-semibold h-[1.5px] bg-desert-green border-none",
          !compact && window.location.pathname !== '/home' ? "mt-12 md:mt-0" : "mt-0"
        )} />
''',
        '',
    ),
    (
        "admin/inertia/components/StyledSidebar.tsx",
        '<img src="/nomad-primary.svg" alt="Project NOMAD Logo" className="h-16 w-16 object-contain" />',
        f'<img src="/{ASSET_MARK}" alt="The Alcove" className="h-16 w-16 object-contain" />',
    ),
    (
        "admin/inertia/components/chat/ChatSidebar.tsx",
        '<img src="/nomad-primary.svg" alt="Project NOMAD Logo" className="h-28 w-28 mb-6 object-contain" />',
        f'<img src="/{ASSET_MARK}" alt="The Alcove" className="w-40 h-28 mb-6 object-contain" />',
    ),
    (
        "admin/inertia/components/BouncingLogo.tsx",
        '''      <img
        src="/nomad-primary.svg"
        alt={alt}
        className={`w-64 h-64 object-contain ${className}`}
      />''',
        f'''      <img
        src="/{ASSET_SPLASH}"
        alt={{alt}}
        className={{`w-96 h-96 object-contain ${{className}}`}}
      />''',
    ),
    (
        "Dockerfile",
        'org.opencontainers.image.title="Project NOMAD" \\\n      org.opencontainers.image.description="The Project NOMAD Official Docker image" \\',
        'org.opencontainers.image.title="The Alcove" \\\n      org.opencontainers.image.description="The Alcove offline knowledge server image" \\',
    ),


    # Alcove deployment runtime names (compose project: the-alcove).
    (
        "admin/app/services/docker_service.ts",
        "public static NOMAD_NETWORK = 'project-nomad_default'",
        "public static NOMAD_NETWORK = 'the-alcove_default'",
    ),
    (
        "admin/app/services/docker_service.ts",
        "public static ADMIN_CONTAINER_NAME = 'nomad_admin'",
        "public static ADMIN_CONTAINER_NAME = 'alcove_admin'",
    ),
]

UPGRADE_BLOCKS = [
    # Converts the earlier partial rebrand (single alcove-primary.svg mark)
    # to the full kit split: banner / mark / splash.
    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''        <img
          src="/alcove-primary.svg"
          alt="The Alcove"
          className={compact ? 'h-12 w-12 object-contain' : 'h-40 w-40 object-contain'}
        />''',
        f'''        <img
          src={{compact ? '/{ASSET_MARK}' : '/{ASSET_BANNER}'}}
          alt="The Alcove"
          className={{compact ? 'h-12 w-12 object-contain' : 'h-[240px] w-auto max-w-full object-contain'}}
        />''',
    ),

    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''          compact ? 'gap-3 p-3 flex-row' : 'gap-2 p-2 flex-col'
''',
        '''          compact ? 'gap-3 p-3 flex-row' : 'flex-col py-[5px]'
''',
    ),
    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''        <h1
          className={classNames(
            'font-bold text-desert-green',
            compact ? 'text-2xl' : 'text-5xl'
          )}
        >
          Command Center
        </h1>''',
        '''        {compact && (
          <h1 className="font-bold text-desert-green text-2xl">Command Center</h1>
        )}''',
    ),

    (
        "admin/inertia/layouts/AppLayout.tsx",
        '''      <hr className={
        classNames(
          "text-desert-green font-semibold h-[1.5px] bg-desert-green border-none",
          !compact && window.location.pathname !== '/home' ? "mt-12 md:mt-0" : "mt-0"
        )} />
''',
        '',
    ),
    (
        "admin/inertia/components/StyledSidebar.tsx",
        '<img src="/alcove-primary.svg" alt="The Alcove" className="h-16 w-16 object-contain" />',
        f'<img src="/{ASSET_MARK}" alt="The Alcove" className="h-16 w-16 object-contain" />',
    ),
    (
        "admin/inertia/components/chat/ChatSidebar.tsx",
        '<img src="/alcove-primary.svg" alt="The Alcove" className="h-28 w-28 mb-6 object-contain" />',
        f'<img src="/{ASSET_MARK}" alt="The Alcove" className="w-40 h-28 mb-6 object-contain" />',
    ),
    (
        "admin/inertia/components/BouncingLogo.tsx",
        '''      <img
        src="/alcove-primary.svg"
        alt={alt}
        className={`w-64 h-64 object-contain ${className}`}
      />''',
        f'''      <img
        src="/{ASSET_SPLASH}"
        alt={{alt}}
        className={{`w-96 h-96 object-contain ${{className}}`}}
      />''',
    ),
]

FAVICON_OLD = f'  <link rel="icon" type="image/svg+xml" href="/alcove-primary.svg">'
FAVICON_ANCHOR = '<link rel="apple-touch-icon" sizes="180x180" href="/favicon-180x180.png">'
FAVICON_LINK = f'  <link rel="icon" type="image/svg+xml" href="/{ASSET_MARK}">'

BG_MARKER = "/* The Alcove: tiled background for the dark theme */"
BG_RULE = f"""
/* The Alcove: tiled background for the dark theme */
[data-theme="dark"] body {{
  background-image: url('/{ASSET_BACKGROUND}');
  background-repeat: repeat;
  background-size: 690px auto;
}}
"""

NOMAD_WORD = re.compile(r"\bNOMAD\b(?!\.md)")


def log(msg: str) -> None:
    print(f"# {msg}")


def apply_hex_map(text: str, mapping) -> str:
    for old, new in mapping:
        text = text.replace(old, new)
    return text


def rebrand_css(path: Path, changed: list) -> None:
    if not path.exists():
        log(f"MISSING {path} (skipped)")
        return
    text = path.read_text()
    marker = "/* Night Ops"
    idx = text.find(marker)
    if idx == -1:
        log(f"WARNING: dark-mode marker not found in {path}; palette rewrite skipped")
        return
    head, tail = text[:idx], text[idx:]
    new_head = apply_hex_map(head, LIGHT_MAP)
    new_tail = apply_hex_map(tail, DARK_MAP)
    if new_head != head or new_tail != tail:
        text = new_head + new_tail
        changed.append(str(path))
        log(f"palette rewritten (section-aware): {path}")
    if BG_MARKER not in text:
        text = text.rstrip() + "\n" + BG_RULE
        changed.append(str(path))
        log(f"tiled dark background rule appended: {path}")
    path.write_text(text)


def rebrand_file(path: Path, changed: list) -> None:
    if not path.exists():
        log(f"MISSING {path} (skipped)")
        return
    text = path.read_text()
    orig = text
    text = text.replace("Project NOMAD&trade;", "The Alcove&trade;")
    text = text.replace("Project NOMAD\u2122", "The Alcove\u2122")
    text = text.replace("NOMAD Score", "Alcove Score")
    text = text.replace("Project NOMAD", "The Alcove")
    # Remaining standalone NOMAD in user-visible copy (never NOMAD.md, never
    # NOMAD_* env vars or lowercase identifiers).
    text = NOMAD_WORD.sub("The Alcove", text)
    if text != orig:
        path.write_text(text)
        changed.append(str(path))
        log(f"names rebranded: {path}")


def apply_block(rel: str, old: str, new: str, root: Path, changed: list) -> None:
    path = root / rel
    if not path.exists():
        log(f"MISSING {path} (skipped)")
        return
    text = path.read_text()
    if old in text:
        path.write_text(text.replace(old, new, 1))
        changed.append(str(path))
        log(f"asset reference updated: {rel}")
    elif new in text:
        log(f"already rebranded: {rel}")
    else:
        log(f"WARNING: expected logo block not found in {rel}")


def rebrand_map_colors(path: Path, changed: list) -> None:
    if not path.exists():
        log(f"MISSING {path} (skipped)")
        return
    text = path.read_text()
    new = apply_hex_map(text, MAP_HEX_MAP)
    if new != text:
        path.write_text(new)
        changed.append(str(path))
        log(f"map colors rebranded: {path}")


def install_assets(assets_dir, public_dir: Path) -> None:
    public_dir.mkdir(parents=True, exist_ok=True)
    for name in ASSETS:
        dst = public_dir / name
        if dst.exists():
            log(f"asset present: admin/public/{name}")
            continue
        if assets_dir is not None and (assets_dir / name).exists():
            shutil.copyfile(assets_dir / name, dst)
            log(f"asset installed: admin/public/{name}")
        else:
            log(f"WARNING: asset {name} not found in {public_dir} or {assets_dir}")


def add_favicon_link(edge: Path, changed: list) -> None:
    if not edge.exists():
        log(f"MISSING {edge} (skipped)")
        return
    text = edge.read_text()
    if ASSET_MARK in text:
        log("already rebranded: favicon link")
        return
    # Earlier partial rebrand pointed the SVG favicon at the old mark.
    if FAVICON_OLD in text:
        text = text.replace(FAVICON_OLD, FAVICON_LINK, 1)
        edge.write_text(text)
        changed.append(str(edge))
        log(f"SVG favicon repointed to {ASSET_MARK}: {edge}")
        return
    if FAVICON_ANCHOR in text:
        text = text.replace(FAVICON_ANCHOR, FAVICON_ANCHOR + "\n" + FAVICON_LINK, 1)
        edge.write_text(text)
        changed.append(str(edge))
        log(f"SVG favicon link added: {edge}")
    else:
        log(f"WARNING: favicon anchor not found in {edge}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Rebrand Project NOMAD as The Alcove")
    ap.add_argument("--src", required=True, help="path to the project-nomad source tree (use . inside the repo)")
    ap.add_argument("--assets", default=None, help="optional directory holding the asset files; "
                    "inside the repo the assets already live in admin/public and this is not needed")
    args = ap.parse_args()

    root = Path(args.src).resolve()
    if not (root / "admin").is_dir():
        print(f"ERROR: {root} does not look like the project-nomad source tree", file=sys.stderr)
        return 1

    assets_dir = Path(args.assets).resolve() if args.assets else None

    changed: list = []

    # 1. assets first (blocks contain the old alt text)
    install_assets(assets_dir, root / "admin" / "public")
    for rel, old, new in BLOCKS + UPGRADE_BLOCKS:
        apply_block(rel, old, new, root, changed)

    # 2. names
    for rel in NAME_FILES:
        rebrand_file(root / rel, changed)

    # 3. favicon
    add_favicon_link(root / "admin" / "resources" / "views" / "inertia_layout.edge", changed)

    # 4. palette
    rebrand_css(root / "admin" / "inertia" / "css" / "app.css", changed)

    # 5. map hardcoded colors
    for rel in MAP_COLOR_FILES:
        rebrand_map_colors(root / rel, changed)

    if not changed:
        log("Nothing to do: source tree is already fully rebranded.")
    else:
        log(f"Done. {len(changed)} file(s) changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
