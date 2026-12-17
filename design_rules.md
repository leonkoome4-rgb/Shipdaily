# Design rules: make it look like a sharp tool a Kenyan developer built and uses, not an AI landing page

## Layout
- The tool is the first thing on screen. No hero banner, no "Welcome to", no marketing block above it.
  At most a plain one-line heading and a one-line explainer, then the inputs.
- Mobile first at 390px wide: one column, 16px side padding, never any sideways scroll.
- Below the tool, at most 3 short sections that add real value (how it's worked out, common mistakes,
  sources/assumptions). No feature-card grids, no testimonials, no pricing, no FAQ walls, no fake footer links.

## Look
- Neutral background: white / off-white (#fafaf9) or, if the tool suits it, a dark neutral (#111).
- ONE accent colour, used only for the main button, focus rings and the key result.
  Never purple, indigo or violet, and never a blue-to-purple gradient (the classic AI look).
  Good picks: deep green, M-Pesa green, ink blue, terracotta, mustard, teal.
- No gradients, glassmorphism, glows, blobs or big soft shadows. 1px borders (#e5e5e5), radius 6–10px.
- System font stack. Body 16px / line-height 1.5. Headings 20–24px, weight 650–700. Numbers use
  `font-variant-numeric: tabular-nums`. Text left-aligned (no centred paragraphs).
- No emoji anywhere. No icon soup: at most 2 simple inline SVG icons, only if they help.

## Words
- Write like a Kenyan developer explaining to a friend: specific, short, slightly dry.
  Use real local detail where it fits (KES, M-Pesa, Paybill, KRA PIN, eTIMS, Safaricom, Nairobi).
- Banned: empower, seamless(ly), unlock, revolutionise/revolutionize, elevate, supercharge, effortless(ly),
  cutting-edge, game-changer, leverage, robust, streamline, "in today's", "look no further", "say goodbye",
  "whether you're", journey, delve, harness, all-in-one, next-level, "your one-stop".
- No exclamation marks in the interface. Buttons say exactly what they do ("Calculate rate", "Copy code").

## Behaviour
- One file. Inline CSS and JS. No CDNs, no external fonts or images, no frameworks. Works offline.
- Correct logic, with realistic example values so it looks real. Results appear instantly.
  A "Copy" button wherever the output is text. Remember inputs in localStorage (inside try/catch).
- Labels on every input, visible focus styles, 44px tap targets, AA contrast.
- A stable `id` on every element the demo touches.
- Small honest note of assumptions where numbers are involved (rates, tax, fees) and "check the official source".
