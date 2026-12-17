---
name: PR Quality
description: Grades whether implementation runs produce merge-ready diffs with test evidence.
stages:
  - implement
labels:
  - value: approve
    score: 1.0
    description: Focused diff, follows conventions, passing test output included.
  - value: insufficient_evidence
    score: 0.5
    description: Plausible change but verification output is incomplete.
  - value: block
    score: 0.0
    description: Correctness bug, skipped checks, or out-of-scope files.
passingScore: 0.8
samplingRate: 100
---
# Rubric

Evaluate the completed implement stage as a strict maintainer. Verify the diff
addresses the acceptance criteria without unrelated churn, and that tests were
actually run. Return approve only for merge-ready work.
