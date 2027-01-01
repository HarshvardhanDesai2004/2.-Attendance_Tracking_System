# Security Agent Report: Services 5 and 6

## Summary

**Review outcome: actionable finding identified.** The review found no actionable vulnerabilities in the new report scoping or regularization ownership/reviewer checks, but found a medium-severity authorization weakness in existing Admin registration routes that is relevant to the broader authentication/authorization review.

The planner, developer, and Test Agent reports were reviewed. Those reports did not identify this existing Admin-session revocation issue. Their described Service 5/6 security controls are consistent with the reviewed implementation. The initial security review made no application-code changes; the user later authorized the remediation documented below.

## Finding

### SEC-1 — Existing Admin routes trust stale session role

- **Severity:** Medium
- **Confidence:** 9/10
- **Affected file:** `app/auth/routes.py`, `is_admin()` at lines 25–28; registration handlers relying on it at lines 148, 172, and 228.
- **Evidence:** `is_admin()` authorizes based on session values without reloading the user or checking the user's current database role and active status. An Admin who is deactivated or demoted after login can continue to access the registration-list and approval/rejection handlers through the existing session. The shared database-backed role guard in `app/authorization/__init__.py` at lines 38–43 does recheck the user's current active status and role.
- **Impact:** A revoked Admin session may retain registration-management privileges beyond the point the account is deactivated or its role changed.
- **Recommended remediation:** Replace the session-only guard on these handlers with the existing database-backed authorization guard, or update `is_admin()` to reload the current user and require both active status and the current Admin role.
- **Test gap:** Existing authentication coverage verifies that an inactive user cannot log in, but does not verify that deactivating/demoting an already-authenticated Admin revokes access.

## Service 5 and Service 6 review

No actionable vulnerability was identified in the reviewed service-level controls:

- Reports derive student scope from the authenticated user's linked Student profile and constrain Faculty courses to the assigned faculty.
- Regularization derives request ownership from the authenticated Student, limits Faculty decisions to assigned courses, allows the documented Admin override, and bars Student decisions.
- New regularization mutation routes use session-bound CSRF validation; input validation and stale-attendance conflict handling are covered by tests.
- The templates use normal Jinja rendering, and the reviewed queries use SQLAlchemy filters rather than unsafe SQL string construction.

The Test Agent report records relevant ownership, reviewer authorization, CSRF, conflict, and regression coverage. This review did not independently execute tests or an exploit reproduction.

## Unresolved deployment risk

`config.py:10` retains a development `SECRET_KEY` fallback. This review did not establish whether any deployment uses that fallback. Production configuration must provide a strong, private secret; using a known fallback could permit forged sessions. This is an environment/configuration risk, not a confirmed deployment finding.

## Remediation and verification

After the finding was reported, the user authorized fixing the highest-severity issue. `is_admin()` in `app/auth/routes.py` now loads the current user from the database, rejects missing or inactive users, refreshes the session role/name, and grants the registration-route check only when the current database role is Admin.

Added regression coverage in `tests/test_auth.py` exercises the registration list, approval, and rejection routes against both a deactivated Admin and an Admin demoted after login.

Actual validation after this fix:

- `.venv\Scripts\python.exe -m pytest -q tests\test_auth.py tests\test_authorization.py` — **12 passed**.
- `.venv\Scripts\python.exe -m pytest -q` — **45 passed, 8 warnings**. The warnings are the existing SQLAlchemy `Query.get()` deprecations in manual-attendance and QR-attendance tests.

The development `SECRET_KEY` fallback risk remains unresolved because deployment configuration was not assessed and remediation was not selected.

## Scope and evidence

Reviewed reports:

- `documentation/multi_agent_workflow/01_planner_agent.md`
- `documentation/multi_agent_workflow/02_developer_agent.md`
- `documentation/multi_agent_workflow/03_test_agent.md`

Relevant implementation cited above:

- `app/auth/routes.py`
- `app/authorization/__init__.py`
- `config.py`

The initial review was based on static inspection and did not execute security-specific runtime checks. The regression and full pytest commands above were run after the authorized authorization fix; no exploit reproduction was performed.
