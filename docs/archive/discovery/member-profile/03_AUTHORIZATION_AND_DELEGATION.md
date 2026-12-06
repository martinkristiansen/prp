# 03 — Authorization, Module Boundaries & Delegation (Revised)

- **Document status:** Discovery Deliverable (Revised Architecture Proposal — **Not Implemented**)
- **Baseline:** Post-Track A Platform Hardening (`app/core/authorization.py`, `app/core/module_registry.py`, `ADR-0003`)
- **Related:** [01_EXISTING_IDENTITY_DEPENDENCIES.md](./01_EXISTING_IDENTITY_DEPENDENCIES.md), [02_CONCEPTUAL_DOMAIN_MODEL.md](./02_CONCEPTUAL_DOMAIN_MODEL.md), [05_PROFILE_LIFECYCLE.md](./05_PROFILE_LIFECYCLE.md), [10_PLATFORM_HARDENING_REPORT.md](./10_PLATFORM_HARDENING_REPORT.md)

---

## 1. Core Platform vs. Optional People Module (`D3` Revised)

### 1.1 Always-Available Platform Capabilities vs. Always-Visible UI
**[Proposal]** Separate **platform availability** from **UI prominence**:
- **Core Platform (`CORE_PLATFORM_MODULES`):** Add minimal `people` (`MemberProfile` directory + read-time display-name resolution) to always-active core platform modules (`auth`, `spaces`, `people`, `events`, `media`, `search`).
  - *Why Core:* Decouples member directory from `tasks` (`GET /rewards/summary`, `frontend/src/App.tsx:340`), enables Core `events`/`ActivityFeed` actor display-name resolution (`ADR-0003` D4), and provides a shared participant anchor for `tasks`, `food`, `inventory`, and `procurement`.
- **Zero-Friction Single-User UX:** Core availability does **not** mean adding a noisy top-level "People" tab for single-user Spaces! Single-user Spaces auto-create one default `OWNER` profile (`OD-11`) and keep People management tucked inside Space Settings / More Menu until a household chooses to add additional profiles or members.
- **Optional Extended People Module (Future — Not Built in Foundations):** Future non-core person features (household calendars, personal dashboards, non-medical preferences) remain eligible for an optional `space_modules` toggle.

### 1.2 Minimal Synchronous Lifecycle Integration Contract (`OD-16`)
**[Proposal]** `people_service` MUST NOT directly own internal business logic of `tasks`, `food`, `procurement`, or future `economy`. Instead, define a **minimal synchronous in-process lifecycle hook contract** within the modular monolith (explicit Python protocol/registry — **no message bus, no plugin framework**):

```python
class ProfileLifecycleHook(Protocol):
    def on_profile_deactivated(self, session: Session, space_id: uuid.UUID, profile_id: uuid.UUID, reason: str) -> None: ...
    def on_profile_erased(self, session: Session, space_id: uuid.UUID, profile_id: uuid.UUID) -> None: ...
```
- Each domain module (`tasks`, future `food` Meal Participants) registers its synchronous hook in-process and runs inside the **same SQLAlchemy transaction** as the profile lifecycle operation.
- **Disabled-module maintenance rule:** Mandatory integrity and privacy hooks (clearing `default_assignee_profile_id`, unassigning pending `TaskInstance`s on archive/erase) execute on DB state **even if the owning optional module is currently disabled**, whereas user-initiated API routes of the disabled module continue returning `403 MODULE_DISABLED`.

### 1.3 Track A Module-Gating Status & Remaining Ambiguous Policies (`OD-22`)
**[Verified Finding — Track A Results]**
- **Fixed in Track A:**
  1. `app/core/authorization.py` + `food.py`/`recipes.py`/`procurement.py`/`quests.py`/`integrations.py` now strictly enforce **1. Auth (`401`) -> 2. Space Membership (`404`) -> 3. Capability (`403`) -> 4. Module Enabled (`403 MODULE_DISABLED`)**.
  2. `app/services/procurement_service.py::maybe_create_restock_suggestion` now checks `is_module_enabled(..., "procurement")` and suppresses automatic restock suggestions when `procurement` is disabled.
  3. `app/api/items.py` resolves `ItemTemplate.domain` before checking `require_module_enabled`.
  4. `app/api/containers.py::get_container` filters stored items by `get_enabled_item_domains`.
  5. `app/api/integrations.py` requires `"inventory"` enabled in addition to `"integrations"`.
- **Deferred to Product Owner Decision (`OD-22`) — Ambiguous Cross-Module Workflows:**
  1. **`tasks` enabled, `inventory`/`food` disabled:** When completing a task with a consumable `TaskResourceRequirement` (`_deduct_consumable_resources`), should PRP skip deduction, still deduct physical stock, or block completion?
  2. **`procurement` enabled, `inventory`/`food` disabled:** When completing a shopping trip with `auto_receive=True` (`_receive_row_into_inventory`), should PRP leave items as `PURCHASED` or reject `auto_receive=True` with `403 MODULE_DISABLED`?

---

## 2. Four-Layer Authority & Participation Model (`D4` Revised)

**[Proposal]** Strictly separate four distinct concepts:
1. **Authentication Identity (`UserAccount`):** Verified `(identity_provider, subject_id)` via trusted proxy boundary.
2. **Space Authorization (`SpaceMembership.role_id`):** Existing RBAC roles (`OWNER`, `MEMBER`, `VIEWER` — unchanged; `ROLE_CAPABILITIES` in `app/core/authorization.py:16-20`).
3. **Domain Participation (`MemberProfile`):** Space-local personhood (`profile_kind`, optional `household_role`, explicit participation eligibility `OD-09`). **Grants zero API capabilities.**
4. **Delegated Authority (Acting-On-Behalf-Of):** Explicit rules governing when an authenticated actor (`actor_id = caller's SpaceMembership.id`) may record an action or spend rewards on behalf of another `MemberProfile` (`beneficiary_profile_id`).

### Key Revisions to `D4`
- **Conservative Reward Redemption Policy (`OD-02` — Approved):** Administrative management authority (`OWNER`) or household write access (`MEMBER`) does NOT grant unrestricted authority to spend another **linked** participant's earned rewards. Approved policy:
  - Self-redemption: allowed for any linked `OWNER`/`MEMBER` for their own profile.
  - Delegated redemption for **passive** profiles (`membership_id IS NULL`): allowed for **`OWNER` only** (`MEMBER` is denied with `403`).
  - Delegated redemption for **another linked** profile: **denied (`403`)** for both `OWNER` and `MEMBER`.
- **Explicit Participation Eligibility (`OD-09`):** Rather than deriving chore rotation eligibility solely from RBAC roles (note: Track A fixed the immediate bug of rotating `VIEWER`s in `app/services/tasks/common.py:142-146`), evaluate an explicit `eligible_for_rotation: bool` flag on `MemberProfile` (default `True` for `ACTIVE` `RESIDENT` profiles excluding `VIEWER`-linked memberships, `False` for `GUEST`s), keeping task-specific participant groups as a clean future extension.
- **Truthful System-Generated Event Attribution (`OD-15`):** Automated or scheduled operations (e.g., `promote_due_scheduled_instances` at `app/services/tasks/chaining.py:122-152` or future scheduled expiry) MUST NEVER use fake/synthetic human user accounts to satisfy `Event.actor_id NOT NULL`. Evaluate `actor_type IN ('USER', 'SYSTEM')` with nullable `actor_id` (enforced by `CHECK ((actor_type = 'USER' AND actor_id IS NOT NULL) OR (actor_type = 'SYSTEM' AND actor_id IS NULL))`) — OR avoid background mutations altogether via lazy validation-time enforcement (`OD-21`).
- **Lazy Validation-Time Guest Expiration (`OD-21`):** As a simpler initial alternative to background cron mutations, evaluate `effective_status = 'EXPIRED' if (profile_kind == 'GUEST' and expires_at <= now()) else status` at read/validation time, eliminating the need for system-generated background `MEMBER_PROFILE_EXPIRED` events in Increment 3!

---

## 3. Proposed Permission Matrix (Summary)

| Operation | `OWNER` (`space:admin`) | `MEMBER` (`space:write`) | `VIEWER` (`space:read`) | Decision Ref |
|---|---|---|---|---|
| List active Space `MemberProfile`s (`display_name`, `profile_kind`, `status`) | Allow | Allow | Allow *(no `email`/`subject_id`)* | `OD-08` |
| View admin `SpaceMembership` list (roles, linked status, contact email) | Allow | Deny (`403`) | Deny (`403`) | `OD-08` |
| Create passive `RESIDENT` profile | Allow | Deny (`403`) | Deny (`403`) | `OD-01` |
| Create bounded temporary `GUEST` profile (`expires_at`) | Allow | Allow *(recommended)* | Deny (`403`) | `OD-01` |
| Link / Unlink / Archive / Erase another `MemberProfile` | Allow | Deny (`403`) | Deny (`403`) | `OD-03`, `OD-04` |
| Grant / Change Role / Revoke `SpaceMembership` | Allow *(last-`OWNER` guarded)* | Deny (`403`) | Deny (`403`) | `OD-04` |
| Complete task on behalf of passive profile | Allow | Allow | Deny (`403`) | `OD-02` |
| Redeem rewards for **passive** profile | Allow | Deny (`403`) | Deny (`403`) | `OD-02` |
| Redeem rewards for **another linked** profile | Deny (`403`) | Deny (`403`) | Deny (`403`) | `OD-02` |
| Export own personal data / Delete own `UserAccount` | Allow *(sole-`OWNER` guarded on delete)* | Allow | Allow | `OD-05` |
