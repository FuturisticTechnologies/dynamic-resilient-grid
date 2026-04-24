# Tabletop exercise 001

**Scenario:** the nightly pipeline publishes a forecast from a model that was never promoted through the gate. The dashboard shows it to analysts.

**Goal:** classify the incident, raise it at the right severity, contact the right people, and decide whether the DPO needs to be told.

**Plan:**

1. Read the scenario aloud; the incident lead opens an incident report from `templates/incident-report.md`.
2. Classify it using `severities.md` (expected: Sev1, wrong model serving).
3. Walk the DPO escalation path in `contacts.md`.
4. Agree the first three actions and who owns each.
5. Write the post-incident review outline.

**Status:** planned. Record the date, attendees and the gaps found in this file once the exercise has been run.
