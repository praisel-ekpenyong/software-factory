---
name: security-review
description: Worker-scoped security checklist the task worker runs before handing a diff to the security stage.
---

# Security review (task worker)

Before finishing implementation, check your own diff for: hardcoded secrets,
unvalidated input reaching a shell/SQL/HTML sink, missing auth checks on new
routes, and new dependencies you cannot justify.
