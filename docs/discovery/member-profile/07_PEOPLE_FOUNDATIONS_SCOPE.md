# 07 — Revised Product Scope, Delivery Increments & Product Principles (`D7`)

- **Document status:** Discovery Deliverable (Revised Scope Proposal — **Pending PO Sign-Off**)
- **Related:** [02_CONCEPTUAL_DOMAIN_MODEL.md](./02_CONCEPTUAL_DOMAIN_MODEL.md), [03_AUTHORIZATION_AND_DELEGATION.md](./03_AUTHORIZATION_AND_DELEGATION.md), [08_IMPLEMENTATION_BACKLOG.md](./08_IMPLEMENTATION_BACKLOG.md), [09_OPEN_DECISIONS_AND_RISKS.md](./09_OPEN_DECISIONS_AND_RISKS.md)

---

## 1. Revised Five-Increment Delivery Roadmap

**[Proposal]** Rather than shipping all of People Foundations in one large monolithic release, reorganize delivery into **five independently verifiable increments** (with security, privacy, and lifecycle prerequisites ALWAYS implemented before exposing functionality that depends on them):

### Increment 0 — Platform Hardening *(Track A — In Progress / Verified Locally)*
- **Scope:** Backup & recovery reliability (`PPL-001`, `PPL-002`), PostgreSQL 16 CI + SQLite FK enforcement + portable Playwright smoke suite (`PPL-003`, `PPL-004`), authorization ordering & role scoping (`PPL-006`, `PPL-007`), actor/beneficiary separation on existing `users` (`PPL-008`), closure of direct `Event(...)` PII bypasses (`PPL-005`), concurrency & cross-module hardening (`PPL-009`, bounded `PPL-033`/`PPL-044`).
- **Entry criteria:** Modular monolith Phases 1–5 (`bfeac6f`, `010_space_modules`).
- **Exit criteria:** Local hardening suite verified (`215` pytest + `tsc/vite build` + `7/7` portable Playwright smoke checks), PLUS live PostgreSQL 16 CI + disposable PostgreSQL restore verification executed in CI/staging before Increment 1 production cutover (`OD-12`).

### Increment 1 — Identity Foundations *(First People Increment — Pending PO Sign-Off)*
- **Scope:** `UserAccount`, `SpaceMembership`, `MemberProfile` schema & controlled maintenance-window migration (`011`–`013` per `OD-13`), trusted identity provider contract (`PPL-014`), automatic default `OWNER` profile (`OD-11`), Core `people` directory API (`GET /api/spaces/<id>/people`) decoupled from `tasks`, `display_name` rendering across `AppHeader`/`Tasks`/`Rewards`/`ActivityFeed` (removing raw `email` & `subject_id` from general views per `OD-08`), and full regression verification of all existing functionality.
- **Entry criteria:** PO approval of `ADR-0004` + resolution of `OD-07`, `OD-08`, `OD-10`, `OD-11`, `OD-12`, `OD-13`, `OD-14`, `OD-17`, `OD-18`; Increment 0 operational gates green on PostgreSQL 16.
- **Exit criteria:** Zero regressions across existing single-user & multi-Space workflows; `tasks` module can be disabled without breaking member directory or `ActivityFeed`; `alembic check` zero drift on PG 16 & SQLite; row-by-row migration verification passes on disposable PG dump copy.

### Increment 2 — Household Participation
- **Scope:** Creating/editing passive `RESIDENT` profiles (no login required), assigning tasks (`DIRECT`, `BOUNTY_POOL`, `claim`, explicit rotation eligibility per `OD-09`) to passive profiles, delegated activity registration with strict dual attribution (`actor_id` vs. `beneficiary_profile_id`) and conservative reward redemption (`OD-02`), `RewardLedger` privacy hardening (`PPL-032`), synchronous `ProfileLifecycleHook` contract (`PPL-024`), and mandatory profile lifecycle & privacy controls (archive, restore, erase profile, simple JSON export).
- **Entry criteria:** Increment 1 verified in production/staging; PO resolution of `OD-01`, `OD-02`, `OD-05`, `OD-06`, `OD-09`, `OD-16`, `OD-20`.
- **Exit criteria:** Passive household member (e.g., child) can be assigned chores, have chores completed by a parent with accurate `actor_id`, earn & redeem points, be archived, and be erased without breaking `events` or `reward_ledger`.

### Increment 3 — Membership and Guest Lifecycle
- **Scope:** Verified account linking (`OWNER` admin-link; claim tokens deferred per `OD-03`), `SpaceMembership` management (grant, role change, revoke with last-`OWNER` concurrency lock `PPL-044`), account suspension/reactivation & account deletion (`OD-05`, `OD-14`), temporary `GUEST` profiles with lazy validation-time expiration & renewal (`OD-21`), historical actor resolution invariant (`PPL-045`, `OD-18`), and legacy `users` contract cleanup (`014`).
- **Entry criteria:** Increment 2 verified; PO resolution of `OD-03`, `OD-04`, `OD-15`, `OD-21`.
- **Exit criteria:** Passive profile can be safely linked to a verified `SpaceMembership` without losing task/reward history; revoking membership immediately blocks access (`404`) without breaking audit history; expired guests are excluded from pickers/access cleanly.

### Increment 4 — Meal Participants *(Deferred & Uncommitted Vertical Slice)*
- **Scope (Candidate Only — NOT Committed):** `meal_plan_participants` in `food` module referencing Core `MemberProfile.id`, participant selection on `MealPlanEntry`, suggested portion factors, recipe scaling, and procurement `shop-missing` integration.
- **Verified Schema Consideration (`app/models/food.py:151,170`):**
  - **[Verified Finding]** `MealPlanEntry.servings` is currently an **`Integer`** column with `CheckConstraint("servings >= 1 AND servings <= 50", name="ck_meal_plan_servings")`.
  - If Increment 4 introduces fractional `portion_factor` (e.g., `2 × 1.0 + 1 × 0.5 = 2.5` servings), the design MUST explicitly choose between: (a) rounding up (`ceil(sum)`) into integer `MealPlanEntry.servings` while keeping `servings` as `Integer`, or (b) widening `MealPlanEntry.servings` to `Numeric(5, 2)` in a dedicated Increment 4 migration. This is documented now so Increment 4 does not encounter a surprise schema conflict.

---

## 2. Evaluation Against PRP Product Principles

| PRP Product Principle | How the Revised People Architecture Honors It |
|---|---|
| **Capture first** | Single-user onboarding requires **zero** extra People setup (`OD-11` auto-creates the `OWNER` profile); passive profiles require only a single `display_name` field (`UX-1`). |
| **Capture through action** | Household participation emerges naturally when assigning a chore or recording a completed task for a family member. |
| **Maintain through use** | Archiving, unlinking, and lazy guest expiration (`OD-21`) keep active pickers clean automatically during normal use without heavy admin rituals. |
| **Integrate where users already are** | Keeps external Authentik/OIDC proxy auth untouched while enabling household participation without forcing every family member to create an IdP account. |
| **Enrich progressively** | Starts with minimal `display_name` + `profile_kind`; account linking happens only when a passive member actually gets a login later. |
| **Ask only what matters** | Strictly excludes DOB, phone, address, avatars, and medical/allergy data — collecting only the minimum needed for resource planning. |

### Architectural Context (Not Implementation Requirements)
The clean separation of `UserAccount`, `SpaceMembership`, and `MemberProfile` naturally supports future PRP directions — *Household Progression & Collaboration*, *Designed for Success*, *The Learning Household*, *Double-loop learning*, and *Cross-domain resource planning* — **without** prematurely implementing any of them in Increments 1–3.

---

## 3. Explicit Scope Exclusions (Non-Negotiable for Increments 1–3)

The following remain **strictly excluded**:
- Medical attributes and allergy safety guarantees (GDPR Art. 9 + safety liability).
- Advanced personal profiling (birth dates, phone numbers, home addresses, avatars, bios).
- Pets / non-human actors.
- Generalized actor frameworks or custom RBAC role builders.
- Real-currency rewards or Economy functionality.
- Games, progression systems, or feature-unlock mechanisms.
- Extended optional People modules.
