---
displayName: Error Alert Intake
triggers:
  - provider: webhook
    event: error_alert
    filter:
      webhook: error-alerts
---
An error monitor fired. Investigate the alert payload and stack trace, find the
owning code path, and drive a fix through the blueprint. Link the alert.
