---
displayName: Ready Issue Intake
triggers:
  - provider: github
    event: issue_labeled
    filter:
      repos:
        - praisel-ekpenyong/software-factory
      labels:
        in:
          - factory-ready
---
Pick up the labeled GitHub issue and guide it through the factory blueprint.
Link any resulting spec or pull request back to the issue.
