# Building the bilingual site

The Astro project lives alongside the Markdown guides in this directory. Use Node.js 24–26 and npm. Run the following commands from `docs/`.

```sh
npm ci
npm test
npm run check
npm run build
npm run preview
```

Open the local URL printed by Astro. The English site starts at `/` and Simplified Chinese at `/zh-cn/`. The navigation links to `docs/` and `examples/` under each language root. Use `npm run dev` for layout work. Pagefind needs a production build. Run `npm run prepare:content` again after changing articles or translations during development.

## Documentation versions

Production uses the GitHub Latest stable release at the original URLs, including `/docs/` and `/zh-cn/docs/`. Development follows the checked-out branch at `/versions/main/`. Earlier stable releases use `/versions/<tag>/`. The product homepage and short installers are shared. Each edition has its own guides, example articles, images, search index and sitemap. The version menu preserves the language and shared heading IDs. It drops a missing heading and falls back to the localized overview for a missing page.

[The build](scripts/build.mjs) reads the registered Markdown, translation catalogs and images from each Git tag, using the current theme, renderer and dependencies throughout. Keep historical routes and images registered in [the content map](content.config.mjs) when adding articles. The build omits new articles from older editions. Check the generated links after changes to shared navigation or interactive examples.

Local builds use numeric release tags in descending version order. A checkout without tags previews development alone. To reproduce production locally, fetch the tags and pass the complete list of published stable tags as a space-separated `STABLE_TAGS` value and the GitHub Latest tag as `STABLE_TAG`. For example, to build the first stable release alongside development, run the following command.

```sh
STABLE_TAGS=v0.6.0 STABLE_TAG=v0.6.0 npm run build
```

Use `npm run preview` to test switching and search. The dev server renders the working tree alone. The build validates all editions together before replacing `dist/`.

## GitHub Pages

The [Documentation site workflow](../.github/workflows/pages.yml) automatically publishes a push to `main` when it changes the site sources, assets, articles, build configuration, release changelog or workflow itself. Keep the push paths in sync with [the article and asset lists](content.config.mjs). Successful Main and Nightly builds also trigger deployments. Publishing a stable release requests a new deployment from `main`. The workflow queries GitHub Latest and all published stable releases, excluding drafts and prereleases. Pull requests run checks only.

Keep **Settings → Pages → Build and deployment → Source** set to **GitHub Actions**. After the checks pass, the workflow uses the configured Pages URL and deploys only `docs/dist/` to the `github-pages` environment. To republish manually, open **Actions → Documentation site → Run workflow**, select `main` and enable **Publish the verified site from main to GitHub Pages**.

Before uploading each production site artifact, the workflow resolves the current Main build recorded in the prerelease notes and checks the matching uploaded archive digest. It writes `dist/channels/main.json` and verifies its public bytes after deployment. A deployment leaves the previous published site intact if the rolling release is temporarily unavailable during replacement. Once the deployed index and the current prerelease agree, the cleanup job retains the indicated Main archive and removes superseded builds. Local builds and pull request checks do not require GitHub release access. The Main installer reads the [public channel index](https://coppertoys.chihosin.ink/channels/main.json) and downloads the identified archive directly from GitHub Releases.

To reproduce the default project URL locally, run these commands from `docs/` in a separate shell.

```sh
export SITE_URL=https://chihosin.github.io/coppertoys/
npm run build
npm run preview
```

Open `/coppertoys/` or `/coppertoys/zh-cn/` on the preview server. Keep the same environment for build and preview. Unset `SITE_URL` and rebuild for a root mount without a sitemap. For a custom domain at the root, set the complete HTTPS origin with a trailing slash. If a local web server already serves `dist/`, test the project mount in a separate checkout.

## How the site fits together

- [site.config.mjs](site.config.mjs) splits the public URL into the canonical origin and a mount path. Astro and Starlight prefix their own generated routes. Use [paths.ts](src/paths.ts) for custom navigation, shared assets and language switches. Markdown uses the same mount via [prepare.mjs](scripts/prepare.mjs).
- [Home](src/components/Home.astro) and [Examples](src/components/Examples.astro) share the [landing layout](src/components/Landing.astro). [PageTitle](src/components/PageTitle.astro) mounts the interactive examples above the long articles. Starlight renders and indexes the articles in both languages.
- [release.mjs](scripts/release.mjs) uses the selected stable tag, falling back to the [changelog](../CHANGELOG.md) for local development, and takes homepage installer commands from [the installation guide](guides/start.md). On a release, align the tag, both Orbit downloads, the README and the Chinese catalog. Identify Main-only functionality explicitly.
- The homepage previews the short commands for `https://coppertoys.chihosin.ink/` locally. Both READMEs use the same short commands. Stable installation guides pin the release assets to their tag. Development guides select the Main channel through the latest installer. The Orbit downloads follow the documentation revision. [install.sh](public/install.sh) and [install.ps1](public/install.ps1) forward to the latest stable installers. After configuring the Pages domain and HTTPS, compare both root URLs against these files before announcing the short commands.
- [check-output.mjs](scripts/check-output.mjs) verifies both language trees, language switches, anchors, CSS and SVG resources, deferred maps, search counts, the replay chapters and the published sitemap. Keep generated pages, copied assets, dependencies and build output out of Git.

## Adding or changing an article

1. Edit the English source in [guides](guides) or the existing [Orbit](Orbit.md) and [A7680C Shield](Simcom-A7680C-Shield.md) articles. Keep relative Markdown links usable on GitHub. Use plain headings, inline link destinations and fenced code blocks.
2. Register new articles, sidebar labels and public images in [content.config.mjs](content.config.mjs). Each article needs a unique basename. Other repository references remain GitHub links unless mapped explicitly in [the content renderer](scripts/content.mjs).
3. Review the matching `i18n/zh-cn/<basename>.json`. Each top-level Markdown block except fenced code has one translation, including the title. Lists and tables each count as one block. Preserve heading depth, link targets, inline code and decimal values. The renderer assigns both languages the same English section IDs.
4. After reviewing all translations, record the English source digest from `shasum -a 256 guides/start.md` using the appropriate filename. Commit the source and translation together. The build rejects stale catalogs. Keep the installation and Orbit commands in sync with the repository README.
5. Run the checks above. The build validates internal links, anchors, assets and search counts. The repository [documentation checker](../tools/check_docs.py) also covers the English guides and command examples.

Pagefind translations live in [zh-CN.json](src/content/i18n/zh-CN.json). [Search.astro](src/components/Search.astro) adds the localized prompt and quick links to Starlight's dialog. Changes in `src/content/docs/` and `public/generated/` are overwritten on the next build.

## Preview checks

Resize the home and examples pages in both languages at default zoom.

- Scroll down past the navigation bar to hide it, then scroll back up by 6 px to reveal it. Check that the documentation sidebars follow the bar and that an open menu remains available.
- Hover a primary and a secondary action. The label rolls up as the icon moves from right to left. Check that the hit area stays fixed. Touch and reduced motion should keep the label and icon still.
- Hover Workflows, move into the last link, then leave the menu. Click to pin the menu, press Tab to reach its links and Escape to return focus. Check that resizing across 1024 px closes the menu.
- At 320 px, check that the page fits without horizontal scrolling. The home page buttons and workflow cards stack vertically.
- At 384 px, check that the main buttons fit side by side. Keep them in view as you resize through 801, 897, 1024, and 1057 px. They should stay on one row.
- At 1023 px, the board follows the introduction. At 1024 px, the board moves beside it. Check that the workflow descriptions line up even when a title wraps.
- At 1440 px, compare viewport heights of 768 and 960 px. The home page headings should share a left edge. The shorter viewport should show the installation bar higher on the page.
- At 1441 px, check that the two vertical rules meet the header. At 1920 px, each outer margin should measure 240 px. The header rule should span the viewport.
- At 2560 px, check that the navigation, board panels, and documentation sidebars stay inside the centered 1440 px frame. The section backgrounds should reach both edges of the window.

At `#workflows`, check the two-by-two grid and the single column below 44 rem of available content width. Match the four heading links to the Workflows menu. Each illustration links to an example and plays once on entry. Hover or focus it again to replay. With reduced motion, all four scenes should show their final state.

The [workflow illustrations](src/components/workflows/) reuse static SVG definitions from the homepage [motion study](src/components/motion/Motion.astro) and its [parts](src/components/motion/Parts.astro). Check that the RF_MAIN highlight reaches R10, the USB pair reaches the connector and the mounting holes stay aligned as the board separates. The thermal illustration switches from D10 on USB-C to U1 on header power. The labels use simulated peaks from the A7680C study. The contours are illustrative.

At desktop and mobile widths, open the three covers at `#cases`, switch A7680C views, follow the image into a case study, change language and verify the current section stays in view. Switch between macOS, Linux and Windows and check that the copied command matches the displayed shell or PowerShell command. With either system color preference, the site should keep its light blue background, dark text and dark footer. Search for `thermal` and `热仿真` in their respective languages. Verify the results point to the matching language.

Open search with Ctrl/⌘ + K. Check the quick links before typing, scroll the results with the input still visible, clear the query and close with Escape. On touch screens check that the cancel button is visible.

At `#prompts`, switch between the Orbit tasks by touch and with the arrow keys. Check that each copy button copies only the question and that each steps link opens the matching section in the current language. Keep the sample replies in [AgentPrompts.astro](src/components/AgentPrompts.astro) aligned with the generated Orbit board and the simulation results in [Orbit.md](Orbit.md).

Check the bilingual 404 page at a missing path. Test language changes from a section and a replay chapter. Verify that the installer matches the published release and that the Orbit source link uses the same tag as the tutorial.

### Cold start

On a cold visit to either homepage at 1073 × 985, check that the board moves before any case PNG downloads. Each case cover loads within 160 px of the viewport. The A7680C gallery loads the selected PNG on demand. Verify that Escape returns focus to the cover. The Orbit and microstrip cards use tutorial artwork until two more board projects are available. Replace their entries in [CaseStudies.astro](src/components/CaseStudies.astro) and register new covers in [content.config.mjs](content.config.mjs).

Landing headings use a small Fusion Pixel subset. After changing Chinese heading text, regenerate it from `docs/` with the following command. The normal site build uses the checked-in WOFF2 and includes the upstream font license.

```sh
cat content.config.mjs src/components/{Home,Workflows,Examples,CaseStudies,AgentPrompts}.astro | uv run --no-project --with 'fonttools[woff]==4.69.1' pyftsubset node_modules/@fontsource/fusion-pixel-12px-proportional-sc/files/*-extra-400-normal.woff2 --text-file=/dev/stdin --flavor=woff2 --output-file=src/styles/landing-sc.woff2
```

### A7680C motion study

The homepage links to `/examples/a7680c/motion/` and `/zh-cn/examples/a7680c/motion/`. The 48-second prototype remains available under `replay/` in place of `motion/`. Both use the same controls. Select a chapter, scrub in both directions and click a key frame to pause. With reduced motion enabled, playback waits for a user action.

The homepage loops all six stages at 1.5× in 48 seconds of visible playback. Check that the active stage advances every eight seconds and returns to Layout after Thermal. The examples page previews just the assembly on entry. The article starts paused. [Showcase](src/components/motion/Showcase.astro) uses the same camera as the full replay. Keep the cut times, still frames and article anchors in [chapters.ts](src/components/motion/chapters.ts). Select each stage and check that the explanation, article link and replay position agree. The homepage requests RF during Checks and thermal during RF. Selecting a stage directly also loads its map. On both Orbit pages, check CH06, select CH24 and advance to CH01. Compare the highlighted path with the pin names in the caption.

The 72-second version uses one SVG camera. The screen coordinates in `src/components/motion/plot.ts` are a rounded illustration derived from the case board with the Python SDK. The origin is the top left of the outline at 10 drawing units per mm. The animation shows selected routes, simplified packages and fills. The exploded positions are illustrative. The displayed length ratio compares the selected straight links with the same links at rest. Keep source projects, production geometry and fabrication outputs outside the site.

Check the SIM pad gap (0.322 mm), USB pair gap (0.22 mm) and STATUS junction (45° to 90°). RF and thermal views select discrete saved plots with their original scales. Recheck registration, legends and probe positions if those plots change.
