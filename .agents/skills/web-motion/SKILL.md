---
name: web-motion
description: "Unified web animation, choreography, gestures, performance, vocabulary, review, audit, and motion cleanup skill. Use when building web animations or transitions, coordinating staggered/multi-part sequences, implementing drag/swipe/sheet gestures, fixing janky animations inside the frame budget, naming a motion effect, reviewing motion diffs, auditing a codebase's animations, finding places that should animate, or removing unnecessary motion."
---

# Web Motion (Consolidated)

> **配布元と独自統合の記録**: 本スキルは `emilkowalski/skills`（GitHub, commit `cdc447ac47ade70daa931b5134a56f9ba0b26e95`）に含まれる Web モーション関連 9 スキル（`animate`, `choreograph`, `gestures`, `animation-performance`, `animation-vocabulary`, `review-animations`, `improve-animations`, `find-animation-opportunities`, `remove-animations`）を 1 つの入口に統合して手元管理するため、`skills-lock.json` から外している。元の判断基準・レシピ・監査テンプレートは `references/` 配下に保持している。

## How to Use This Skill

1. Identify the user's motion task from the routing table below.
2. Read **only** the matching reference file(s) in `references/` before proposing or editing code.
3. Also align with `innerface-design/DESIGN.md` and `wiki/pages/concepts/デザインの規則.md` (`transition: all` 禁止、`:active` の `scale(0.97)`、`prefers-reduced-motion` 対応など) when working inside `innerface` repositories.

## Routing Table

| Situation / Request | Read First | Additional Files (when needed) |
|---|---|---|
| Build an animation or transition from scratch | [references/animate.md](references/animate.md) | [references/animate-recipes.md](references/animate-recipes.md) |
| Coordinate multiple elements moving together (stagger, hero entrance, view swap, multi-step flow) | [references/choreograph.md](references/choreograph.md) | [references/choreograph-recipes.md](references/choreograph-recipes.md) |
| Build or fix drag, swipe, fling, drawer, sheet, pull-to-refresh, or hold gestures | [references/gestures.md](references/gestures.md) | [references/performance.md](references/performance.md) |
| Fix jank, dropped frames, layout thrashing, or choose composite-only / CSS vs JS / `will-change` | [references/performance.md](references/performance.md) | — |
| Reverse-lookup a vague motion description into its exact term | [references/vocabulary.md](references/vocabulary.md) | — |
| Review an animation diff or component against a high craft bar | [references/review.md](references/review.md) | [references/review-standards.md](references/review-standards.md) |
| Audit a whole codebase's motion and write prioritized improvement plans (read-only) | [references/improve.md](references/improve.md) | [references/improve-audit.md](references/improve-audit.md), [references/improve-plan-template.md](references/improve-plan-template.md) |
| Find places that don't animate yet but should (read-only proposal) | [references/find-opportunities.md](references/find-opportunities.md) | — |
| Find and remove unnecessary animations ("feels slow", "over-animated") | [references/remove.md](references/remove.md) | — |

## Core Defaults (Always On)

- **Restraint first**: Ask whether an element should animate at all. High-frequency keyboard actions and dense operational controls usually should not.
- **Composite-only properties**: Prefer `transform`, `opacity`, and `clip-path` over layout-triggering properties. Never use `transition: all`.
- **Interruptibility**: State transitions should stay interruptible (CSS transitions or spring-driven gestures), not locked behind uninterruptible keyframes.
- **Accessibility**: Honor `prefers-reduced-motion: reduce` for non-essential motion.

## Related Skills

- UI polish & component craft beyond motion: `emil-design-eng`
- Apple-style physicality, translucent depth & typography: `apple-design`
- Mobile browser native feel (tap highlight, `100dvh`, safe-area, sticky hover): `mobile-native`
- Sonner toast notifications: `ask-sonner`
