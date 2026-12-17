# Images for the board

Pick the first source that fits the card. Record where each image came from on the card: `--prompt` and `--tool` for anything generated, and `--source-url`, `--license` and `--attribution` for anything found.

## 1. Generated images

1. **Check which image tools you have.** Search your tools for "generate image" or "image".
2. **Ask before using a paid tool.** Paid generation costs the user money or credits. Ask once per session, and say how many images you plan to make.
3. **Write the prompt from the row's axis.** Keep the subject, framing and style the same across takes, and vary only the axis. Otherwise the takes differ in five ways and the human can't tell what they're choosing between.
4. **Match the project's style.**
   - Concepts: pencil sketches on cream paper.
   - Animation tries: pixel art on a flat chroma-green background.
   - Mockups: screenshots of the real UI or game.
5. **Match the format to the card.**
   - Sprite strips: one horizontal strip of frames per image, on a flat background colour.
   - UI: the real viewport size.

## 2. Quick sketches you draw yourself

Use these when no image tool is available, or for layouts and diagrams.

1. Write an SVG or HTML file in a scratch folder outside `.board/`. The board accepts only PNG, JPEG, GIF and WebP, so always render sketches to PNG.
2. Render it:
   ```bash
   google-chrome-stable --headless=new --disable-gpu --hide-scrollbars --window-size=800,600 --screenshot=/tmp/take1.png file:///path/take1.html
   ```
   (or `chromium` / `brave`)
3. Add the PNG as the card's `--src`.

Good for wireframes, layout variants, colour palettes, type pairings, flow diagrams and silhouette tests.

## 3. The real project

The strongest `mockup` and `final` cards are captures of the working thing:
- the app in a browser (preview tools or headless Chrome)
- a game frame
- a Blender viewport (`look`)
- a rendered component

Add `--paths` with the files that produced it.

## 4. Real-world references

Search open-licence collections:
- Wikimedia Commons
- The Met Open Access (public domain)
- Smithsonian Open Access
- Rijksmuseum
- NASA
- Poly Haven (CC0)
- Unsplash (Unsplash licence)

For UI work, competitor or inspiration screenshots are fine as private references: label them `reference only, not for shipping`.

`--src <url>` downloads the image into `assets/`. Some sites block plain downloads. If that happens, fetch the image another way into a fresh scratch folder and pass the local path.

Copy the license string exactly as the source page states it, e.g. `CC BY-SA 4.0` or `Public domain`. If you can't confirm the license, write `unverified`.

## Rows for other kinds of projects

| Project | Example rows (axis) |
|---|---|
| Game | character concept (what makes it read at 64px), ability (what the hit looks like), arena (mood) |
| Web app | landing hero (layout density), empty state (tone), onboarding (steps vs. single page) |
| Brand | logo (geometric vs. hand-made), palette (warm vs. cool anchor), type pairing |
| Mobile | home screen (tab bar vs. feed-first), card style (flat vs. layered) |
| 3D / Blender | lighting (time of day), material (worn vs. clean), camera (framing) |
| Architecture / backend | data-flow diagram (sync vs. queue), module boundaries (where the seam goes) |
