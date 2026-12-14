---
document_id: SOP-010
title: General Machine Failure Diagnosis
document_type: diagnostic_sop
equipment_type: generic industrial machinery
revision: "1.0"
status: synthetic_demonstration
language: en
synthetic: true
fault_codes:
  - ERR-900
keywords:
  - machine failure
  - symptom triage
  - root-cause investigation
  - sensor evidence
  - escalation
  - maintenance work order
---

# SOP-010 — General Machine Failure Diagnosis

> **Synthetic demonstration content — not an authoritative procedure.** This
> fictional SOP exists only for a portfolio and retrieval demonstration. Do not
> use it to operate, diagnose, or repair real equipment. Follow the actual
> equipment documentation, approved site procedures, and qualified-person rules.

## 1. Purpose and Scope

This document is an entry point when a maintenance report contains several
symptoms, an unknown subsystem, or an alarm without a clear cause. The simulated
project code `ERR-900` is a corpus label only; it is not an industry-standard
fault code or a real manufacturer's alarm. The guide provides a safe, evidence-led
triage sequence and points to specialized SOPs. It does not replace a
manufacturer's approved procedure, a site risk assessment, or specialist
diagnosis.

Start by separating **observations** from **interpretations**. A high process
temperature, changing RPM, torque indication, tool-wear record, vibration alarm,
hydraulic pressure value, or cooling status may justify investigation; no single
reading proves a root cause. Some channels listed here are typical optional plant
instrumentation and are not present in every machine. AI4I 2020 contains point-wise
air temperature, process temperature, rotational speed, torque, and tool wear,
plus labels Machine failure, TWF, HDF, PWF, OSF, and RNF. The failure labels are
not sensor measurements or root-cause confirmations. They must not be used as
evidence that a described component failed.

AI4I rows are independent observations without genuine machine identifiers or
timestamps. Do not create a machine timeline by sorting UDI or file order.
`Machine failure` and the failure-mode labels should be preserved as separate
dataset outcomes; do not assume they form mutually exclusive classes or
reconstruct one from another. The failure-code mapping in this corpus is
simulated and kept separate from AI4I labels.

## 2. Symptoms and Detection

An initial report may include a protection trip, poor product quality, abnormal
noise, a thermal alarm, unstable speed, excessive load, a fluid indication, a
signal dropout, or an operator concern. Capture the exact native alarm, affected
asset identifier from approved records, date and time, process step, operating
state, sensor names and units, recent maintenance, and the reporting person's
direct observations.

For each value, state whether it was directly measured, displayed by a control,
calculated from other readings, or inferred. A temperature difference is a
derived comparison; estimated mechanical power calculated from torque and RPM is
also derived. Neither should be described as a separate sensor measurement.
Record missing or suspect signals rather than silently filling them. A correlation
between readings may prioritize investigation, but does not establish cause.

## 3. Possible Causes

Consider only categories supported by observations, and allow several to remain
open until verified:

- **Mechanical:** wear, looseness, binding, misalignment, imbalance, or a
  damaged tool, bearing, coupling, or workholding component.
- **Electrical or drive-related:** alarm, supply, motor, control, or feedback
  issue requiring qualified review.
- **Thermal or cooling:** elevated heat input, reduced heat removal, ambient
  change, or an unreliable temperature channel.
- **Hydraulic or fluid system:** pressure instability, leakage, restricted flow,
  fluid condition, or an unreliable transducer where such a system exists.
- **Sensor or data:** missing, stale, mis-scaled, misidentified, or noisy
  measurements; incorrect timestamps or transformation.
- **Operational or process:** changed load, setup, material, tool, recipe, or
  operating sequence.

## 4. Troubleshooting Procedure

1. **Establish a safe state.** Follow the actual alarm response and site stop-work
   rules. If there is uncontrolled motion, smoke, fluid spray, damaged guarding,
   a protective trip, or an unknown hazard, stop through the approved method,
   keep clear, and notify the responsible supervisor. Do not reset protection
   merely to continue diagnosis.
2. **Preserve the evidence.** Record native alarm text and code, time, process
   phase, operating state, recent changes, and which readings are directly
   observed. Preserve available logs before an authorized reset. Do not replace
   native codes with the simulated codes in this corpus.
3. **Check data quality and context.** Confirm units, channel identity, timestamp,
   measurement location, and whether values are measured or derived. Compare
   only with a documented, comparable operating state. Treat missing, stale, or
   implausible readings as an uncertainty to resolve.
4. **Prioritize a subsystem without declaring a cause.** A spindle thermal
   warning points to [SOP-001](SOP-001-spindle-overheating.md); vibration to
   [SOP-002](SOP-002-abnormal-vibration.md); speed fluctuation to
   [SOP-003](SOP-003-rotational-speed-instability.md); torque or load to
   [SOP-004](SOP-004-excessive-torque.md); tool concerns to
   [SOP-005](SOP-005-tool-wear-and-replacement.md). Hydraulic pressure, cooling,
   drive, and signal issues are covered by SOP-006 through SOP-009. Use more than
   one reference when symptoms span systems.
5. **Assign qualified inspection.** The relevant maintenance or engineering
   specialist should follow the actual equipment documentation and site
   isolation, lockout/tagout, stored-energy, and electrical controls. The person
   should test hypotheses using approved methods and record what evidence
   supports or contradicts each one.
6. **Decide on operation and escalation.** The responsible authority determines
   whether the equipment stays out of service, can undergo an authorized
   controlled test, or needs specialist review. Unknown limits, conflicting
   evidence, or recurrent alarms are reasons to escalate, not to guess.

## 5. Recommended Corrective Actions

**Operator-level actions** are limited to safe observation, alarm and process
context recording, reporting, and following site instructions for affected
output. Operators must not access hazardous components, bypass interlocks,
change protected settings, or attempt repairs.

**Qualified maintenance actions** follow the actual approved work instruction
for the diagnosed subsystem. They may include a qualified inspection, validated
measurement, authorized adjustment, or documented part replacement. Record
findings, isolation, work, part identity, and release approval.

**Engineering and specialist actions** are appropriate for interacting symptoms,
unclear evidence, recurring events, or changes that affect process limits.
Distinguish confirmed defects from hypotheses in the work order. A suggested
action is not guaranteed to resolve the problem; document post-work verification.

## 6. Escalation Conditions

Keep the machine out of service when any protection trips, motion is
uncontrolled, a leak or electrical hazard is suspected, guarding is damaged,
measurements needed for safe operation are unreliable, or an approved limit is
unknown. Escalate to qualified electrical, mechanical, hydraulic, controls,
quality, or process personnel as the evidence requires. Stop work if isolation
cannot be confirmed. Never bypass a safety device or continue production to
force a diagnosis.

## 7. Verification After Maintenance

The work record should capture initial symptoms, native alarms, relevant
measurements and provenance, uncertainty, diagnosis, authorization, corrective
action, and responsible personnel. After approved maintenance, a qualified
person should complete the actual commissioning or return-to-service checks.
Review relevant sensor readings at controlled operating states, confirm alarm
behavior, check product or process quality where applicable, and document the
comparison with machine-specific requirements. Use actual limits; this document
defines none. If the symptom recurs or evidence conflicts, return to specialist
diagnosis rather than closing the issue on an assumed root cause.

## 8. Related Documents

- [SOP-001 — Spindle Overheating](SOP-001-spindle-overheating.md)
- [SOP-002 — Abnormal Vibration](SOP-002-abnormal-vibration.md)
- [SOP-003 — Rotational Speed Instability](SOP-003-rotational-speed-instability.md)
- [SOP-004 — Excessive Torque](SOP-004-excessive-torque.md)
- [SOP-005 — Tool Wear and Replacement](SOP-005-tool-wear-and-replacement.md)
- [SOP-006 — Hydraulic System Pressure](SOP-006-hydraulic-system-pressure.md)
- [SOP-007 — Cooling System Failure](SOP-007-cooling-system-failure.md)
- [SOP-008 — Motor and Drive Faults](SOP-008-motor-and-drive-faults.md)
- [SOP-009 — Sensor and Signal Faults](SOP-009-sensor-and-signal-faults.md)
