---
name: filming-software
description: "Make a product film or photographic render of software — a website or app filmed on a real screen with deliberate shot lists, close/wide alternation, hard cuts, offline frame-by-frame rendering, and ffmpeg encoding. Use when planning, capturing, rendering, or verifying launch videos, product films, demo trailers, hero loops, or device-framed product shots."
disable-model-invocation: true
---

# Filming Software (Consolidated)

> **配布元と独自統合の記録**: 本スキルは `ibelick/skills`（GitHub, MIT License, commit `aa3806d9817883d1c9d7a0a31d14d22d2da06571`）に含まれる 3 スキル（`filming-software`, `photographing-software`, `device-frames`）を 1 つの入口に統合し、`innerface` の運用規約に合わせた優先注記を加えて手元管理するため、`skills-lock.json` から外している。

## innerface 優先ルール（原典既定より常に優先）

1. **ハイ方針と音響の優先**: 原典は「音声なし（No sound unless supplied）」を既定とするが、`innerface` の動画ハイ方針（`wiki/raw/inbox/decisions/2026-12-05_12-11相談スライドと動画のハイ方針確定.md` 等）で SE（キーボード打鍵音・鍵切替・トランジション等、BGM なし）や構成・確定コピーが決まっている場合は、常にハイ方針を優先する。
2. **配置先とバイナリ保管（`AGENTS.md` 準拠）**: 生成スクリプト、HTML/CSS、タイムライン設定、ライセンス記録（`licenses.md` 等）は `innerface-design` 配下へ置いてコミットする。`*.mp4`・`*.webm`・`*.wav` 等の重いバイナリは `.gitignore` で除外しつつ、`/tmp/` には置かず永続ディレクトリ（リポ内 `work/` や `~/work/innerface-media/` 等）へ出力・保管する。
3. **セキュリティとデータ境界（`AGENTS.md` 準拠）**: 研究参加者の生データ、資格情報、非公開実名、および `innerface` の復号鍵フラグメント（`#k=...`）や非公開コンテキストは撮影・収録対象に絶対含めない（デモ用ダミーデータまたは公開許可済みデータのみを使用する）。
4. **造形・書体・表記の整合**: テロップ・背景・UI モックを併用する場合は `innerface-design/DESIGN.md` と `wiki/pages/concepts/デザインの規則.md`（サービス名は全面小文字 `innerface`、`Space Grotesk` + `Noto Sans JP`、ウォームテック配色・粒状）に従う。

## Routing & Companion References

- **動画本編のカット割り・カメラ移動・ハードカット編集・オフライン描画・`ffmpeg` 計測**: 本ファイル（下記 §1〜§8）
- **実寸ビューポートでの 2× キャプチャ・画面発光・光学被写界深度・室内 HDRI 照明**: [references/photographing-software.md](references/photographing-software.md)
- **MacBook / Studio Display / iPhone / iPad の論理解像度・ベゼル・角丸・ノッチ寸法**: [references/device-frames.md](references/device-frames.md)

---

# Filming software

A short film of the software: real pages on a real screen, a camera that moves like an
operator's, shots joined by hard cuts. Fast, confident, no decoration.

Every frame must pass as a photo: build it with `photographing-software`
([references/photographing-software.md](references/photographing-software.md))
and device geometry from `device-frames`
([references/device-frames.md](references/device-frames.md)).
This skill adds the story, the shots, the moves, the edit, the render and the checks.

Use the project's tools. Check before assuming (`ffmpeg -encoders | grep libx264`, a
headless Chrome); ask before adding dependencies.

**Pipeline:** brief → capture → shot list → preview → offline render → encode → measure → report.

## 1. Brief

- **Deliverable:** 1920 × 1080 at 30 fps by default; 3840 × 2160 for hero use; 1080 × 1350
  or 1080 × 1920 for social; 24 fps for a filmic feel, 60 only for fast UI motion. Ask only
  when the choice changes the film.
- **Length:** hero loop 12–25 s, social 15–30 s, launch film 30–60 s.
- **One line per shot, written first:** open on the promise (the hero), 2–4 proofs, end on
  the payoff (pricing, download, closing call to action).
- **Open close, not wide.** The first frame is the hook: a text macro across the headline,
  or a detail of the product, then cut wide. A full-screen opening that slowly pushes in is
  a screenshot that moves; nobody watches past it.
- **Stay on the product.** The home page usually holds the whole story; film its sections
  before reaching for other pages. Add a page only when it shows something the home page
  does not (features, pricing, a showcase). Docs, changelogs, blogs and about pages are
  text walls: leave them out unless they are the point of the film.
- **Keep hardware unbranded:** no manufacturer logos, and add no copy that claims a partnership.

## 2. Capture

- Capture each page whole at the device's viewport and 2×, one screen at a time. Scroll the
  page once first so reveal animations have played.
- **Hide only bars** after the first screen: fixed or sticky elements under ~30% of the
  viewport tall (headers, cookie and chat bubbles). A taller sticky block is a pinned
  section; hiding it leaves blank screens.
- Never film checkout, sign-in, sign-up, account, trial, legal or status pages, or anything
  behind a login the user did not supply.
- **Look at every capture.** Blank bands, missing images, a banner over the hero or an
  error page mean it is not ready. A missing page is an error, never a white screen.
- **Screen recordings** are a texture locked to the timeline: seek each frame, never let it
  free-run. Native resolution and frame rate; letterbox, never stretch.

## 3. Shot list

Write it as a table before rendering: `# | Page | Move | Length | Scroll | Aim | Focus`.
A 25 s home-page loop that works:

| # | Shot | Move | Length |
| --- | --- | --- | --- |
| 1 | Headline, read across | Text macro | 3.5 s |
| 2 | Hero into the product demo, page scrolling | Turn | 4.5 s |
| 3 | One value in a feature card | Text macro | 3 s |
| 4 | The row of feature cards | Slide | 4.5 s |
| 5 | One element to another, other side of the screen | Rack focus | 4.5 s |
| 6 | Closing call to action, back to the whole screen | Pull out | 4.5 s |

- **One idea per shot.** Close shots 3–3.5 s, wide and travelling shots 4.5–5 s, up to
  8 s for a long scroll or a recording; never under 2.5 s. Uneven lengths give rhythm;
  six shots of 5 s is a slideshow.
- **Rhythm is close / wide / close.** Each proof is a pair: the whole section, then one
  detail in it (a value, a button, a line of copy), or the reverse. The detail is what the
  viewer remembers.
- **The screen fills the frame.** No room, bezel or desk unless asked. At yaw the far edge
  shrinks, so solve for the distance that still covers it with ~5% margin:
  `d = (w/2) · (cos(yaw) / (m · tan(hfov/2)) − sin|yaw|)`, capped by
  `d ≤ h / (2 · m · tan(vfov/2))`, `w`, `h` the screen in metres, `m ≈ 1.05`.
- **Opening shots keep the top of the screen:** menu bar and browser bar at the top edge.
  They make it read as a real computer.
- **Every cut changes scale or angle.** Full → close (headline, price, one card) → full.
  Never two shots of the same scale and move in a row; alternate the turn left, front, right.
- **Moves** (camera; the page may also scroll):

  | Move | Change | Use |
  | --- | --- | --- |
  | Scroll | page 1–2 screens, distance −3% | Opening, long sections |
  | Drift | aim ±3% of the screen, yaw 3° | Between bigger moves |
  | Push in | distance −35 to −40%, onto the headline | The promise, a price |
  | Pull out | the reverse | Closing on a whole page |
  | Turn | yaw 13°, slightly closer than full | Variety; shows depth of field |
  | Slide | aim ±0.28 screen widths at ~0.66 × full distance | Along a row of cards |
  | Rack focus | focus crosses in 0.8–1.5 s, camera nearly still | Attention from one element to another |
  | Text macro | 0.3 × full distance, f/1.4-like, aim drifts 0.2 widths | The opening line; one detail per proof |

- **Scroll at reading speed:** 150–350 CSS px/s, at most 2 screens a shot, never rounded to
  whole pixels.
- **Level:** roll 0; `pitch = atan(tan(tilt) · cos(yaw))` keeps the lid's verticals parallel.
- **Focus on the message**, following the scroll. One rack focus per film.

## 4. Motion

- **Moving through every cut.** Ease in over the first quarter, then constant speed to the
  last frame (a glide). Easing to a stop before a cut reads as a stutter. Ease out only to
  land the final shot. No end holds except on the last shot.
- **Handheld barely there, or off:** ±0.15–0.4° yaw and pitch, ±0.15° roll, ±0.5% distance
  at 0.5–3 Hz, seeded by sequence time so it never resets at a cut.
- **Constant across the film:** lens, field of view, room, light, grade, grain, device.

## 5. The edit: hard cuts

- **Cut, always, by default.** Zero-length, frame to frame. Load the next shot's page into
  its slot before the cut so the first frame is ready; a cut that lands on a loading or
  half-drawn frame is a blink.
- **Cut on motion:** both shots moving, the incoming one already at speed or starting a
  scroll. Cut to a different scale or angle so it reads as an edit, not a jump.
- **Dark ↔ light pages:** keep the cut and let the brightness change be the punch. Use a
  0.3 s dissolve only if the user asks for something softer.
- **Fade through black** (0.3 s a side) only to open or close a non-looping film.
- No dissolves by default, no wipes, zooms, spins, light leaks, flashes or glitches.
- **Loop:** cut from the last shot straight into the first; start and end on different
  scales so the loop point reads as one more cut.
- **Ending (optional):** a still logo or one line on the brand background, cut in and held
  2–3 s. No animated logo reveals, buttons or URL cards unless asked.

## 6. Preview, then render offline

- **Preview** at 960 × 540 and the final frame rate. Grab two frames per shot (start and
  end) into a contact sheet and look at it before rendering: the aim on the right element,
  the text sharp, no room or bezel at the edges, neighbours differing in scale. Fix aims
  from what you see, never from page coordinates measured in another viewport. Then get
  the user's OK on the shot list.
- **Never record in real time** (screen capture, `MediaRecorder`). For each frame `n`: set
  time `n / fps`, seek any recording, render the full photo pipeline at the final size,
  read the pixels.
- **Grain per frame,** seeded by frame number, 0.03–0.06.
- **No motion blur needed** for these moves (a few px per frame). Faster moves: average 4+
  sub-frames over a 180° shutter.
- **No shimmer:** mipmapped, anisotropic screen texture, no subpixel pattern. Check a moving
  close-up at 100% first.

## 7. Encode

- H.264, `yuv420p`, CRF 14–18, preset slow, `+faststart`, at the render frame rate:
  `ffmpeg -f image2pipe -framerate 30 -c:v mjpeg -i - -c:v libx264 -preset slow -crf 14 -pix_fmt yuv420p -movflags +faststart out.mp4`
  (JPEG frames at 0.95, or PNG).
- Offer a web copy (H.264 CRF 22–24 or VP9 WebM). Thin coloured text softens in 4:2:0;
  offer ProRes 4444 on request.

## 8. Measure the file

Check the encoded file, never the preview.

- **Timing:** `ffprobe` duration, frame count and rate match the shot list (sum of shots,
  minus any dissolves).
- **Cuts land clean:** per-frame luma
  (`-vf "scale=320:-1,signalstats,metadata=print:file=stats.txt" -f null -`). A step at a cut
  is expected; a dip or spike lasting one or two frames around it is a blink (a frame that
  was not ready). Away from cuts, steps stay under ~3/255.
- **No stray jumps:** `tblend=all_mode=difference` spikes only at the planned cuts.
- **Screen fills the frame:** the outer 2% of several frames per shot is screen content.
- **Contact sheet:** the middle frame of each shot plus the frames either side of each cut
  (`select='eq(n,A)+eq(n,B)…',scale=640:-1,tile=2x4`). Every page complete, the headline
  sharp and readable at half size, neighbours differ in scale or angle.
- **Watch it at full size as a stranger would.** Anything that reads as rendered, as a
  screen recording or as a slideshow: fix the cause.

**Report:** output path, size, frame rate, length, codec; the shot list as rendered (page,
move, length, transition); cut-frame check result; device, room and its licence; every
approximation (synthetic menu bar and browser chrome, approximate hardware, hidden bars,
capped page height, letterboxed recordings, no motion blur).
