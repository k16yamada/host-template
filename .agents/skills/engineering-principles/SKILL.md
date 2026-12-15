---
name: engineering-principles
description: "Consolidated engineering principles covering domain modeling, type safety, boundary discipline, root-cause debugging, simplification, safe migrations, behavior-focused testing, and verification discipline. Use when making non-trivial architectural, debugging, refactoring, or testing decisions."
disable-model-invocation: true
---

# Engineering Principles (Consolidated)

> **配布元と独自統合の記録**: 本スキルは `backnotprop/pstack`（GitHub）の `principle-*` 24 スキルをカテゴリ別の 1 スキルに統合して手元管理するため、`skills-lock.json` から外している。`innerface-host` の `AGENTS.md`（4 層ハーネス、最小テスト原則、判断材料がない事項は山田へ確認）が常に優先する。

## How to Use

Pick the relevant category below and read the matching file in `references/` before acting.

| Category | Reference File | Included Principles |
|---|---|---|
| **Design, Domain Modeling & Types** | [references/design-and-types.md](references/design-and-types.md) | Foundational Thinking, Model the Domain, Boundary Discipline, Type System Discipline, Redesign from First Principles, Exhaust the Design Space, Experience First |
| **Debugging, Root Causes & Concurrency** | [references/debugging-and-root-causes.md](references/debugging-and-root-causes.md) | Attack the Premise, Fix Root Causes, Separate Before Serializing Shared State |
| **Refactoring, Simplification & Migrations** | [references/refactoring-and-migrations.md](references/refactoring-and-migrations.md) | Laziness Protocol, Subtract Before You Add, Minimize Reader Load, Migrate Callers Then Delete Legacy APIs, Outcome-Oriented Execution, Make Operations Idempotent, Sequence Verifiable Units |
| **Testing, Proof & Measurement** | [references/testing-and-verification.md](references/testing-and-verification.md) | Prove It Works, Test Behavior Not Implementation, Explain the Number |
| **Execution, Leverage & Context** | [references/execution-and-leverage.md](references/execution-and-leverage.md) | Build the Lever, Encode Lessons in Structure, Guard the Context Window, Never Block on the Human (`AGENTS.md` 優先注記付き) |

## Quick Triggers

- **2 回以上同じ前提の修正が失敗した** → `Attack the Premise` ([debugging-and-root-causes.md](references/debugging-and-root-causes.md))
- **バリデーションや型境界の設計に迷った** → `Boundary Discipline` / `Type System Discipline` ([design-and-types.md](references/design-and-types.md)) + `typescript-best-practices`
- **リファクタや大規模移行の順序を決めたい** → `Subtract Before You Add` / `Sequence Verifiable Units` ([refactoring-and-migrations.md](references/refactoring-and-migrations.md))
- **テストの粒度・書き方に迷った** → `Test Behavior, Not Implementation` / `Prove It Works` ([testing-and-verification.md](references/testing-and-verification.md))
- **ベンチマークや性能数値を報告する** → `Explain the Number` ([testing-and-verification.md](references/testing-and-verification.md)) + `benchmark-checklist`
