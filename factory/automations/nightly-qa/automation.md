---
displayName: Nightly QA Sweep
stage: qa
triggers:
  - provider: schedule
    event: cron_fired
    schedule:
      cron: "0 2 * * 1,4"
---
Run the QA sweep stage against staging and file what you find as issues for the
main blueprint. (Cron is UTC: 02:00 on Mondays and Thursdays.)
