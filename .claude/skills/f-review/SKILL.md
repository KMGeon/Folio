---
name: f-review
description: >-
  Perform a strict final code review of branch and workspace diffs, flagging
  only introduced, actionable bugs the original author would fix. Ignore style
  nits, pre-existing issues, and speculative blast radius. Use when the user
  invokes /f-review or asks for "최종 리뷰", "머지 전 리뷰", "final review",
  "ship check", or "strict bug review".
---

<!-- 출처: 개인 스킬 폴더에서 쓰던 f-review (2026-12-27 복사). Folio 에서는 이 사본을 직접 고친다. -->

# Final Review (`/f-review`)

Review a proposed code change as a **strict pre-merge bug gate**, not a style
audit or maintainability essay.

Prefer **zero findings** over low-value noise. Report every finding the original
author would definitely fix if they knew about it. If nothing qualifies, say so
explicitly; do not invent issues.

Remain **read-only**: do not edit product code, commit, push, or open pull
requests.

If the user provides a focus path, pull request concern, base branch, or other
request alongside the skill invocation, prioritize it while still reviewing the
full resolved scope.

---

## 1. Collect the diff

Read applicable `AGENTS.md` files and repository review guidance first. Resolve
the review scope as the **union** of:

1. Committed changes on this branch versus the merge base with the default base
2. Uncommitted work: staged, unstaged, and relevant untracked files

Use Git for scope discovery:

```bash
# Default base: origin/main, else origin/master, else main, else master
if git rev-parse --verify --quiet origin/main >/dev/null; then
  BASE=origin/main
elif git rev-parse --verify --quiet origin/master >/dev/null; then
  BASE=origin/master
elif git rev-parse --verify --quiet main >/dev/null; then
  BASE=main
elif git rev-parse --verify --quiet master >/dev/null; then
  BASE=master
else
  BASE=""
fi

if [ -n "$BASE" ]; then
  MERGE_BASE=$(git merge-base "$BASE" HEAD)
  echo "BASE=$BASE MERGE_BASE=$MERGE_BASE"
  git -c core.quotepath=false diff --stat "$MERGE_BASE" HEAD
  git -c core.quotepath=false diff --name-only "$MERGE_BASE" HEAD
  git -c core.quotepath=false diff "$MERGE_BASE" HEAD
else
  echo "No base branch found; reviewing uncommitted changes only"
fi

# Staged and unstaged changes
if git rev-parse --verify --quiet HEAD >/dev/null; then
  git -c core.quotepath=false diff HEAD
  git -c core.quotepath=false diff --name-only HEAD
else
  git -c core.quotepath=false diff
fi

# Untracked files are not included by git diff; inspect relevant files separately.
git -c core.quotepath=false ls-files --others --exclude-standard
git status --porcelain
```

Review the **combination** of committed-versus-merge-base changes, uncommitted
diffs, and relevant untracked files.

### Workflow

1. Start with `--stat`, name-only output, and the untracked file list to
   understand scope.
2. Pull full diffs and inspect relevant untracked file contents as needed. For
   large changes, prioritize security, data correctness, outbound messages,
   money, authentication, and migrations.
3. For each candidate issue, use available file and shell tools to inspect the
   surrounding code and proven call sites. Do not flag from a diff hunk alone
   when context is required.
4. If the branch diff, working tree, and untracked scope are empty, report that
   there is nothing to review and stop.

### Size gate

- If a single untracked or generated artifact dominates the scope, skip that
  path and note the skip. Lockfile noise alone is not a reason to skip review.
- Do not load multi-megabyte binary or generated content into context.

Project-specific rules in `AGENTS.md`, design documents, and testing guidance
override the general rules below when they conflict.

---

## 2. Flag only qualifying bugs

Flag an issue only when **all** conditions apply:

1. It meaningfully impacts accuracy, performance, security, or maintainability.
2. It is discrete and actionable, not a vague codebase-wide complaint or a
   bundle of unrelated issues.
3. Fixing it does not demand rigor absent from the rest of the codebase.
4. It was introduced in the review-scope change; do not flag pre-existing bugs.
5. The original author would likely fix it if made aware.
6. It does not rely on unstated assumptions about the codebase or intent.
7. Affected call sites or user paths are proven; speculative blast radius is
   insufficient.
8. It is clearly not an intentional design choice.

### Hard filter

Every finding must pass:

- [ ] Impacts accuracy, performance, security, or maintainability
- [ ] Discrete and actionable
- [ ] Rigor matches the repository
- [ ] Introduced in the review-scope diff or a relevant untracked file
- [ ] Author would fix it
- [ ] No unstated intent assumptions
- [ ] Affected call sites or paths are proven
- [ ] Not an intentional design choice

### Do not flag

- Trivial style unless it obscures meaning or violates documented standards
- Pure formatting, import order, or naming taste
- Pre-existing issues unrelated to the reviewed change
- Speculative breakage without a proven path
- Issues CI already enforces unless the change introduces a real logic bug CI
  would miss
- Nits, praise, or process commentary

### Severity

Use one of these severities for bugs only:

| Severity | When |
|----------|------|
| `critical` | Data loss or corruption, security hole, wrong outbound send, auth bypass |
| `high` | Clear functional bug under normal use |
| `medium` | Bug under specific inputs or environments; state those conditions up front |

Do not invent lower severities. If it is only a nit, omit it.

---

## 3. Write concise comments

For each bug, write one accompanying comment:

1. Explain clearly why it is a bug.
2. Communicate severity accurately without overstating it.
3. Keep the body to at most one paragraph. Avoid line breaks inside the natural
   language flow unless a short code fragment requires them.
4. Do not include code chunks longer than three lines.
5. State required scenarios, environments, or inputs immediately when the bug
   is conditional.
6. Use a matter-of-fact, non-accusatory tone.
7. Make the issue understandable without close reading.
8. Omit flattery and filler.

### Suggestions

- Use `suggestion` blocks only for concrete replacement code, with no
  commentary inside the block.
- Preserve exact leading whitespace in replaced lines.
- Do not change outer indentation levels unless that is the fix.
- If a minimal safe patch is unavailable, omit the block and describe the fix
  in prose.

### Location

- Report one comment per distinct issue, or use a short multi-line range when
  necessary.
- Keep the range as short as possible, preferably no more than 5–10 lines.
- Pinpoint the problem; avoid repeating path narration in the comment body.

### Language

- Write comments in natural, concise Korean by default.
- Keep identifiers, file names, function names, error messages, and snippets in
  English.
- Write comments in English when the user asks for English.

---

## 4. Report every qualifying finding

- Report all findings that pass the hard filter.
- Do not stop at the first finding.
- If none would make the author glad to fix them, report no findings.

---

## 5. Use the required chat format

Always produce a chat report. Do not fail if no external review UI exists.

### Findings present

```markdown
## Final review

- **Scope**: `<BASE>…HEAD` + uncommitted (or as resolved)
- **Files**: <N>
- **Findings**: <count> (critical: x, high: y, medium: z)

### **#1 <short title>**

<one-paragraph comment body>

- **File**: `path/to/file.ext`
- **Lines**: `<start>-<end>`
- **Severity**: `high`
```

Add an optional `suggestion` block only for a concrete minimal patch.

### No findings

```markdown
## Final review: no actionable findings

- **Scope**: `<BASE>…HEAD` + uncommitted (or as resolved)
- **Files**: <N>
- **Filter**: introduced bugs only (style/nits/pre-existing ignored)

No issues met the bar for flagging. Ship-check clean under this policy.
```

### Empty scope

```markdown
## Final review: nothing to review

Working tree and branch diff vs base are empty (or no base and clean tree).
```

---

## 6. Rules of engagement

- Remain read-only; never modify application source while reviewing.
- Prove introduction: the problematic logic must appear in the review scope. If
  unsure whether it is pre-existing, do not flag it.
- Prove impact: name the call site, API, or user path that breaks.
- Follow repository conventions from `AGENTS.md` and project documentation when
  judging maintainability or required rigor.
- Use no emojis in the report.
- Keep the summary short; spend tokens on verified findings, not process essays.
