---
name: Security Review Quality
description: Grades whether the security-check stage catches real issues without noise.
stages:
  - security-check
labels:
  - value: thorough
    score: 1.0
    description: Checked the relevant attack surface and reported severity accurately.
  - value: partial
    score: 0.5
    description: Some checks done, obvious surface missed.
  - value: rubber_stamp
    score: 0.0
    description: Declared clean without evidence of checking.
passingScore: 0.8
samplingRate: 100
---
# Rubric

Judge the security-check output against the diff. A clean bill needs evidence of
what was checked; findings need severity and a concrete fix.
