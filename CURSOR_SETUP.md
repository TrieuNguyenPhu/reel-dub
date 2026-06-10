# Cách dùng bộ cấu hình Cursor

1. Copy `.cursor/`, `.cursorignore`, `.cursorindexingignore` vào root repository.
2. Mở lại repository trong Cursor để rules/index được nạp lại.
3. Kiểm tra Project Rules trong Cursor Settings.
4. Dùng Plan mode cho task có nhiều hơn một bước.
5. Chỉ attach `05-project-context.mdc` khi task liên quan nhiều phần của hệ thống.
6. Không paste toàn bộ source vào chat; dùng `@path`, `@symbol`, hoặc chỉ rõ file.
7. Mỗi chat chỉ giải quyết một mục tiêu có acceptance criteria rõ ràng.
8. Sau một milestone, dùng command `compact-handoff` rồi mở chat mới.

## Prompt khởi đầu tối ưu token

```text
Goal: <một kết quả cụ thể>.

Scope:
- allowed: <paths/modules>
- forbidden: unrelated refactors and new dependencies

Acceptance:
- <observable behavior 1>
- <observable behavior 2>

Constraints:
- reuse existing patterns
- inspect before editing
- no deploy/apply/destructive commands

Validation:
- run only relevant lint/type/tests, then report exact results

Start by inspecting the referenced files and produce a concise plan. Do not edit until the plan is coherent.
```
