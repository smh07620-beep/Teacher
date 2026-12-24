# Codex project instructions — PGY RBAC

This repository is the PGY / medical laboratory technologist training and assessment system. Treat the following RBAC rules as project-level requirements for every related change.

## Current architecture

- Production Flask composition is owned by `teacher_app.factory.create_app()` and exposed by the thin `pgy_app:app` WSGI shim. The old root `app.py` / `teacher_app/legacy_host.py` were deleted in 2026-12 (production never imported them); do not recreate them. Tests that need the old scratch tables use `tests/legacy_schema.py`.
- Backend domain logic lives under canonical `teacher_app/` packages. Frontend is under `static/`; `system-admin.js` is a compatibility/state shell and new product logic belongs in the responsibility-specific admin/runtime modules.
- `user_accounts` and authorization use the canonical roles below while continuing to normalize historical `learner`, `teacher`, and `manager` values for old accounts/data.
- Existing server-side role validation and frontend role labels must preserve legacy-account compatibility without reintroducing legacy authorization as the source of truth.
- Keep the current SQLite/PostgreSQL compatibility unless a separate migration task explicitly changes the database architecture.

## Canonical roles

Use these role codes in new code:

- `student` — 學員
- `clinical_teacher` — 臨床教師
- `group_leader` — 組長
- `education_admin` — 教學管理者
- `system_admin` — 系統管理者
- `auditor` — 稽核／唯讀

Legacy compatibility during migration:

- `learner` -> `student`
- `teacher` -> `clinical_teacher`
- `manager` -> `education_admin`

Do not silently map `system_admin` to clinical signing privileges.

## Scope model

Authorization must consider both role and scope. Recommended canonical scopes:

- student: `self`
- clinical_teacher: `group`
- group_leader: `group`
- education_admin: `organization`
- system_admin: `system`
- auditor: `authorized_readonly`

A role alone must never grant access to every learner in the system.

## Required access rules

| Role | View | Create / modify | Sign / approve |
|---|---|---|---|
| student | Own assigned materials, exams, progress, evaluation results | Own answers, evidence, reflections, feedback | No |
| clinical_teacher | Own group | Evaluation, exam grading, teacher feedback (own group) | May sign only trainees of the own group; never themselves |
| group_leader | All trainees and teacher records in own group | Group materials, question bank, course scheduling, permitted group records | May countersign / review group records |
| education_admin | Cross-group teaching data and progress | Accounts, assignments, courses, evaluation templates | May perform final administrative confirmation |
| system_admin | System settings, accounts, permissions, audit records | Roles, permissions, service and system configuration | Must NOT replace a clinical teacher or sign professional clinical evaluations |
| auditor | Historical data within authorized scope | No | No |

## Non-negotiable security requirements

1. Enforce authorization on the Flask server. Frontend hiding alone is never sufficient.
2. Every write API must validate the authenticated user, canonical role, scope, and target resource.
3. `system_admin` may administer the system but cannot create, edit, or sign a clinical professional evaluation as the evaluator.
4. `auditor` is strictly read-only.
5. A student cannot read or modify another student's answers, evidence, reflection, progress, or evaluations.
6. A clinical teacher is limited to the own group, the same evaluation and grading scope as the group leader (hospital decision 2026-12-24). Nobody evaluates or grades themselves.
7. A group leader is limited to the leader's group.
8. An education administrator may coordinate across groups but must not impersonate the clinical evaluator.
9. Signed/finalized evaluation data must not be silently overwritten. Corrections must use an explicit return/correction workflow and preserve the previous version.
10. Security-sensitive actions must create an append-only audit event containing actor, role, action, target, timestamp, and relevant before/after metadata when appropriate.
11. Never trust role, employee ID, group, evaluator identity, score, signature status, or authorization scope sent only from browser JavaScript.
12. Do not expose secrets, admin keys, database credentials, session secrets, or environment values to frontend code or logs.

## Evaluation workflow

> 2026-12-22：下方逐人指派／簽核狀態流程的舊程式已移除，由課程評核步驟（`teacher_app/pgy/course_steps.py`：
> 學員送出 → 教師評核 → 學員確認，未達標另開一次重評）取代。教師的評核範圍是「自己組別的課程」。
> 2026-12-24 起，臨床教師與組長批改申論題的範圍相同（自己組別），任何人都不能批改自己的考卷。
> 跨領域評核（IPE）：學員先寫參與過程與心得，教師依 30/30/20/20 權重評分。
> 舊資料表保留不刪，不可在程式中 DROP。

Use this state model unless existing data requires a compatible extension:

`draft -> submitted -> teacher_signed -> leader_reviewed (when required) -> finalized`

Correction flow:

`teacher_signed/leader_reviewed/finalized -> returned_for_correction -> submitted -> ...`

Finalized records should be immutable through ordinary edit endpoints.

Recommended status labels shown to users:

- 未開始
- 學習中
- 待評核
- 待教師簽核
- 待複核
- 已完成
- 未通過需補訓
- 退回更正

## Permission naming

Prefer explicit permission constants instead of repeated string comparisons. Example permission vocabulary:

- `course.view`, `course.edit`
- `exam.take`, `exam.manage`
- `evaluation.submit`, `evaluation.review`, `evaluation.sign`, `evaluation.countersign`, `evaluation.finalize`
- `student.view_self`, `student.view_assigned`, `student.view_group`, `student.view_all`
- `user.manage`, `role.manage`, `audit.view`, `system.manage`

Centralize permission decisions in backend helper functions/decorators rather than scattering `if role == ...` across routes.

## Migration requirements

When implementing this RBAC model:

- Existing `learner`, `teacher`, and `manager` accounts must continue to log in during migration.
- Normalize legacy roles to canonical roles at the authorization boundary.
- Update account creation/edit validation, admin role selectors, labels, session user payloads, and API serialization.
- Add persistent assignment/scope data instead of relying only on a user's preferred group.
- Existing records must remain readable; do not delete or rewrite historical evaluation records destructively.
- Include a safe database migration path for both SQLite and PostgreSQL.

## Testing requirements

Add or update tests for at least these cases:

- student cannot read another student's data
- student cannot call admin/write/sign endpoints
- clinical teacher can access own-group trainee and cannot access another group
- clinical teacher can sign own-group trainee evaluation
- group leader cannot operate outside own group
- education admin can manage cross-group teaching configuration but cannot impersonate clinical evaluator
- system admin can manage accounts/roles but cannot perform clinical evaluation signing
- auditor cannot mutate any protected resource
- finalized evaluation cannot be overwritten by normal edit API
- legacy roles still resolve to their canonical roles during migration

## Implementation style

- Make the smallest coherent change that preserves existing functionality.
- Prefer backward-compatible schema migrations.
- Keep authorization logic readable and testable.
- Do not weaken existing authentication/session protections to make RBAC easier.
- Before finishing an RBAC change, search for every use of legacy role values (`learner`, `teacher`, `manager`) and update or deliberately preserve it.
- Document any new tables, columns, environment variables, endpoints, and migration steps in the repository README or a dedicated `docs/` file.

## 前端施工規則（2026-10 大改起適用）

1. 一個畫面只有一個擁有者檔案；要改該畫面就改該檔，不新增 `*-fix-*.js` 之類的補丁檔。
2. 不覆寫別人的全域函式。需要「某事發生後做什麼」就發事件：`window.dispatchEvent(new CustomEvent('teacher:material-opened', {detail}))`，其他模組 `addEventListener`。
3. 不用 `MutationObserver` 改畫面；畫面由 render 函式依狀態一次畫好。純監測用途需在檔頭註明。
4. 不用文字比對判斷狀態，一律看 `data-*` 屬性或狀態物件。
5. 2026-12 改版起，新畫面樣式只用 `static/app/ui.css`（`.ui-btn`、`.ui-card`、`.ui-status-*`、`.ui-progress`、`.ui-empty`、`.ui-skel`）；全站功能列與教師工具只由 `static/app/shell.js` 負責。舊畫面暫用 `static/design-tokens.css`。新程式不得加 `!important`，不得寫 `text-[11px]` 之類小於 12px 的任意字級。
6. `python tools/ui_debt_report.py` 統計補丁檔、`MutationObserver`、`!important`、小字級數量；`tests/test_ui_debt_budget_20261016.py` 只准減少不准增加。
7. 進度、輪詢類請求要批次或退避（見 `AppApiClient.pollBackoff`），不要每個操作各打一次 API。


## 2026-12 改版用詞（全站一致）

教材（要讀／看的）、考試（線上作答；不再用考卷）、實作評核（DOPS、mini-CEX）、跨領域評核（IPE）、討論紀錄、課程。狀態色：完成＝綠、進行中＝藍、等別人處理＝灰、逾期／未通過＝紅；區域色只用在頂部色帶（PGY 紫、院內綠）。
