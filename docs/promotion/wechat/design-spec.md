# WeChat promo · design & publishing notes

## Language choice

Use **Simplified Chinese** as the body language. 微信公众号 readers are
Chinese-speaking; an all-English body lowers read-through. Keep product and
technical identifiers in English (`Text Fitter`, `Smart Trim`, `max_chars`,
`mmr`, `algorithm`, `Sigstore`) because they match the UI and the docs. If the
account has an overseas audience, append a short English TL;DR rather than
writing the whole post in English.

## Visual system

| Token | Value | Use |
| --- | --- | --- |
| Ink | `#0A0F1E` | Hero and CTA background |
| Panel | `#0B1220` | Code blocks |
| Accent | `#22D3EE` / `#67E8F9` | Rules, markers, highlights |
| Brand blue | `#1C64F2` | Plugin icon / cover artwork |
| Body | `#334155` on `#FFFFFF` | Long-form text |
| Positive | `#F0FDF4` / `#166534` | "works well" cards |
| Caution | `#FFFBEB` / `#92400E` | "characters vs tokens" note |

Typography: system sans (`PingFang SC` / `Microsoft YaHei`) for body, 15px,
1.85 line-height; monospace (`SFMono-Regular`, `Menlo`, `Consolas`) for
section labels (`00 / PROBLEM`), parameters, and algorithm paths. Section
labels use 2px letter-spacing, 11px, accent-adjacent color `#0E7490`.

Layout: one column, `max-width: 677px`, 16px side padding. Every section opens
with a mono label, then a 20px heading with a 3px cyan left rule. Use rounded
cards (`border-radius: 10–12px`) with hairline borders instead of shadows.
Keep the palette to ink + one cyan accent + one brand blue; green/orange only
for scope cards.

## Files

- `article-zh.md` — clean copy for review or import into Markdown editors
  (mdnice / 135 editor).
- `article-zh.html` — standalone, inline-styled article. Open in a browser,
  select all, copy, paste into the WeChat Official Account editor. WeChat
  strips `<style>` blocks and classes, so all styles are inline.

## Cover art (900 × 383, 2.35:1)

Dark `#0A0F1E` field with a faint cyan grid (opacity 6–8%). Left side:
mono eyebrow `DIFY TOOL PLUGIN`, large white `TEXT FITTER`, cyan subtitle
`把长文本，裁到刚刚好`. Right side: the plugin icon (`_assets/icon.svg`)
enlarged on a rounded dark tile, with a thin `[ ]` window-bracket motif echoing
the icon. Keep the central 900 × 383 safe area free of small text; WeChat
crops the square share card from the center.

## Publishing checklist

- Title: 《10 万字长文塞不进上下文？用 Text Fitter 裁到刚刚好》 (backup titles in
  `article-zh.md`).
- Abstract: use the line under the title in `article-zh.md`.
- WeChat bodies do not make ordinary external links clickable; add the GitHub
  URL to **阅读原文** (`https://github.com/AlexMultiAgent/dify-plugin-text-fitter`)
  and keep the visible URL for readers who copy it.
- Verify version references (`0.0.5`) against `manifest.yaml` before publishing.
- Media: WeChat accepts PNG/JPG cover uploads; export the cover design from
  Figma/Canva or screenshot a 900 × 383 browser canvas.
