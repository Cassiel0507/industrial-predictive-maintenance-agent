---
document_id: SOP-009
title: Sensor and Signal Faults
document_type: troubleshooting_sop
equipment_type: generic industrial instrumentation
revision: "1.0"
status: synthetic_demonstration
language: en
synthetic: true
fault_codes:
  - ERR-503
keywords:
  - sensor fault
  - signal quality
  - missing measurement
  - calibration
  - wiring
  - data validation
---

# SOP-009 — Sensor and Signal Faults

> **Synthetic demonstration content — not an authoritative procedure.** This
> fictional SOP exists only for a portfolio and retrieval demonstration. Do not
> use it to operate, diagnose, or repair real equipment. Follow the actual
> equipment documentation, approved site procedures, and qualified-person rules.

## 1. Purpose and Scope

Use this guide when an industrial measurement is missing, frozen, unstable,
implausible, inconsistent with another indication, or associated with a sensor
or communication alarm. The simulated code `ERR-503` is a project-specific
retrieval label, not a standardized instrumentation code or a real manufacturer's
alarm. This document supports evidence quality checks and qualified escalation.
It does not specify calibration intervals, wiring pinouts, test voltages, or
repair procedures.

The scope includes point sensors and signal paths in generic equipment, such as
temperature, speed, torque, vibration, pressure, flow, and current indications.
Not every machine has every channel. AI4I 2020 has air temperature, process
temperature, rotational speed, torque, tool wear, product type, and target labels;
it does not include raw waveforms, timestamps, vibration, pressure, current, or
sensor-health fields. Do not infer sensor faults for a dataset row merely because
a modeled failure label is positive. Dataset labels are not instrumentation
diagnoses.

## 2. Symptoms and Detection

Potential signal symptoms include missing values, repeated identical values
despite changing process state, abrupt jumps, impossible units, excessive noise,
communication dropouts, disagreement between redundant channels, or a displayed
value that conflicts with an independent approved observation. Record the
channel identity, timestamp, units, source system, alarm, operating context, and
whether the value is measured, transformed, estimated, or manually entered.

Plausibility is contextual. A number can look reasonable but still be stale,
mis-scaled, delayed, or associated with the wrong asset. A disagreement between
two channels can reflect location or response-time differences rather than a
failed sensor. Use the actual signal specification and data-acquisition design.
In offline datasets, check missingness, type, range, units, and row mapping, but
do not treat independent observations as a time sequence.

## 3. Possible Causes

- **Sensor:** drift, damage, contamination, unsuitable range, poor mounting, or
  calibration status outside approved requirements.
- **Signal path:** loose or damaged cable, connector issue, grounding or shielding
  concern, electrical interference, or communication interruption.
- **Configuration:** wrong channel mapping, units, scaling, engineering range,
  timestamp alignment, filter, or sampling configuration.
- **Process:** a rapid but real change, sensor response lag, different measurement
  location, or a condition outside the channel's intended range.
- **Data handling:** null conversion, duplicate or misidentified asset record,
  stale cache, transformation defect, or an incorrect join.

## 4. Troubleshooting Procedure

1. **Preserve the original indication.** Record the value, units, native alarm,
   channel or asset identity, timestamp, operating state, and any recent
   maintenance or configuration change. Preserve raw values where authorized
   before filtering, rescaling, or resetting a system.
2. **Check data context.** Confirm the channel maps to the expected sensor and
   equipment, the timestamp is plausible, and the units and scaling match the
   controlled configuration. A value in the wrong unit or from a stale record
   should not be used to diagnose the machine.
3. **Assess signal plausibility.** Review missing, constant, discontinuous, or
   out-of-range readings against the actual sensor specification and normal
   process context. Treat range violations as a prompt to investigate, not proof
   that the sensor itself failed; the process may be abnormal.
4. **Compare only valid channels.** If the equipment provides redundant or
   related measurements, compare location, response time, calibration status,
   sample interval, and units. Do not average conflicting values until the reason
   for disagreement is understood. A comparison can narrow the question but may
   not identify the faulty component.
5. **Request qualified inspection.** Only qualified personnel may inspect
   wiring, connectors, sensor mounting, or electrical cabinets. They must follow
   approved isolation and electrical safety procedures. Calibration or
   substitution with a reference instrument must use authorized equipment and
   the applicable work instruction.
6. **Separate instrumentation from process faults.** If the signal is valid and
   the abnormal reading is independently corroborated, route the case to the
   relevant machine subsystem owner. If signal quality remains uncertain, mark
   the affected value as unverified and do not treat it as conclusive evidence.
7. **Escalate repeated or cross-channel issues.** Involve controls, data, or
   instrumentation specialists when multiple channels share dropouts, mapping
   problems, or timing inconsistencies.

## 5. Recommended Corrective Actions

**Operator-level checks** may include recording displayed status, confirming the
visible channel label, noting process conditions, and reporting a missing or
implausible reading. Operators must not disconnect sensors, open cabinets, or
change calibration values.

**Qualified instrumentation or electrical personnel** may validate a sensor,
check signal wiring under approved isolation, verify configuration against
controlled records, or replace and calibrate a device using its actual approved
procedure. Record before-and-after values, instrument identity, calibration
status, and configuration revisions.

**Controls and data specialists** may review channel mapping, sampling, time
alignment, communication, and transformation logic. Preserve raw observations
and document any filtering or corrections. Do not silently replace missing
measurements with plausible-looking values or remove alarms from the record.

## 6. Escalation Conditions

Mark readings as unverified and keep the affected function out of service when
its protective measurement cannot be trusted, a safety-related alarm is
unexplained, a signal indicates uncontrolled operation, or the prescribed
calibration status is unknown. Escalate suspected electrical damage, exposed
wiring, repeated channel loss, conflicting safety channels, or a mapping defect
that may affect several machines. Follow the site's defined safe state; do not
bypass an interlock because a sensor is suspected.

## 7. Verification After Maintenance

Document the original signal, raw and displayed values, channel identity, work
performed, calibration or configuration record, isolation, and approval.
Qualified personnel should verify the sensor against its approved reference and
confirm correct units, scaling, time behavior, communication, and association
with the intended channel. Where relevant, compare with an independent approved
measurement under a controlled condition. Confirm alarms behave according to
the actual specification and that no unsupported value substitution was made.
This document provides no universal accuracy tolerance or calibration interval;
use the applicable equipment and site requirements. Reopen the investigation if
the same data-quality symptom returns.

## 8. Related Documents

- [SOP-001 — Spindle Overheating](SOP-001-spindle-overheating.md):
  temperature-channel concerns.
- [SOP-003 — Rotational Speed Instability](SOP-003-rotational-speed-instability.md):
  speed-feedback faults.
- [SOP-006 — Hydraulic System Pressure](SOP-006-hydraulic-system-pressure.md):
  pressure transducer issues.
- [SOP-010 — General Machine Failure Diagnosis](SOP-010-general-machine-failure-diagnosis.md):
  evidence quality during multi-symptom diagnosis.
