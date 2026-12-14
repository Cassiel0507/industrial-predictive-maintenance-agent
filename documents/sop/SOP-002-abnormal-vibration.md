---
document_id: SOP-002
title: Abnormal Vibration
document_type: troubleshooting_sop
equipment_type: generic industrial rotating machinery
revision: "1.0"
status: synthetic_demonstration
language: en
synthetic: true
fault_codes:
  - ERR-204
keywords:
  - abnormal vibration
  - imbalance
  - misalignment
  - bearing condition
  - looseness
  - frequency analysis
---

# SOP-002 — Abnormal Vibration

> **Synthetic demonstration content — not an authoritative procedure.** This
> fictional SOP exists only for a portfolio and retrieval demonstration. Do not
> use it to operate, diagnose, or repair real equipment. Follow the actual
> equipment documentation, approved site procedures, and qualified-person rules.

## 1. Purpose and Scope

Use this guide when an operator, alarm, or condition-monitoring system reports
unusual vibration in a generic motor, spindle, pump, or other rotating assembly.
It organizes safe observation, review of trends, and referral for qualified
diagnosis. The simulated project code `ERR-204` is only a retrieval label. It is
not a standard vibration code and is not associated with a real manufacturer.

This document does not prescribe vibration severity limits, sensor placement,
balancing tolerances, bearing clearances, or corrective repair steps. Vibration
limits and measurement methods depend on machine design, speed, mounting, sensor,
and site engineering requirements. AI4I 2020 does not contain a vibration
measurement. Its rotational speed and torque are separate point-wise variables;
neither one proves that vibration exists or identifies its cause.

## 2. Symptoms and Detection

Possible observations include a new vibration alarm, increased measured vibration
at a monitored point, a change in vibration at a similar operating state, audible
roughness, or a repeated protective stop. An operator may report that a symptom
appears only during acceleration, at a particular load, or after a tool or
component change. Record the report precisely and avoid touching the machine to
judge vibration by hand.

Useful monitoring records include sensor location and orientation, measurement
units, operating speed, load, date, and trend history from the same measurement
method. A frequency spectrum can help a qualified analyst compare repeating
patterns with shaft rotation, harmonics, or bearing-related components. This is a
high-level analytical concept, not a diagnosis: overlapping sources, mounting
resonance, process forces, and measurement artifacts can produce similar patterns.
A peak at a frequency does not by itself prove a defect.

Where available, compare vibration with RPM, torque, alarm history, and process
events. A simultaneous rise in load and vibration may justify investigating the
load path, but it does not establish causality. Temperature, tool wear, or process
quality may provide additional context. State which values were measured and which
are operator observations or hypotheses.

## 3. Possible Causes

- **Mechanical:** imbalance, coupling or shaft misalignment, looseness, damaged
  bearings, wear, a bent rotating element, or a change in mounting condition.
- **Operational:** an altered workpiece, tool, process, speed, or load that changes
  dynamic forces.
- **Electrical or drive-related:** uneven torque production, a drive control
  issue, or a motor fault that creates a changing mechanical response.
- **Instrumentation:** a loose sensor mount, damaged cable, incorrect orientation,
  poor calibration, electrical noise, or incompatible analysis settings.
- **Thermal:** changing fit or alignment as components warm; this remains a
  hypothesis until verified against actual conditions.

## 4. Troubleshooting Procedure

1. **Respond to the alarm safely.** Follow the approved stop criteria and site
   procedure. If there is severe noise, visible movement, a guard issue, smoke, or
   a protective trip, stop work and keep clear. Do not approach, touch, or remove
   a guard to obtain a better observation.
2. **Record what was observed.** Capture alarm text, time, affected assembly,
   operating state, RPM and torque if available, recent process changes, and
   whether the condition is continuous or intermittent. Note whether data came
   from a sensor, an alarm, or a person. An isolated observation without context
   cannot establish a trend.
3. **Compare like with like.** A qualified person should compare readings from
   the same sensor position and method at a comparable speed and load. A higher
   value under a different operating state may be expected; a persistent change
   under comparable conditions warrants investigation. Check for gaps, saturation,
   sensor movement, or a change in units before interpreting the plot.
4. **Review frequency content at a suitable level.** A condition-monitoring
   specialist may inspect a spectrum and trend, relate candidate peaks to shaft
   speed, and consider harmonics or bearing signatures. Request corroborating
   evidence, such as a repeat measurement or an independent inspection. Do not
   label a bearing defective from a single peak alone.
5. **Inspect only after safe isolation.** Qualified maintenance personnel must
   follow approved site isolation and lockout/tagout procedures before inspecting
   couplings, fasteners, bearings, or alignment. Look for documented evidence of
   looseness, wear, contamination, or a recent change; do not perform an
   improvised adjustment.
6. **Escalate unresolved or worsening cases.** Keep the equipment out of service
   if the condition is severe, a protection trips, or safe operation is uncertain.
   Route specialist findings to reliability or engineering staff.

## 5. Recommended Corrective Actions

**Operator-level actions** are limited to safe reporting, reviewing permitted
displayed trends, documenting process context, and following site stop-work rules.
Do not touch rotating assemblies or remove protective devices.

**Qualified maintenance actions** may include checking specified fasteners and
mountings under isolation, verifying alignment or balance with approved tooling,
and replacing a component only when diagnosis and equipment documentation support
it. Record before-and-after measurement locations and methods. Any balancing or
alignment work must use approved procedures and competent personnel.

**Specialist review** is appropriate when spectra are ambiguous, repeated
measurements disagree, bearing condition is uncertain, or vibration returns after
maintenance. Review possible process, drive, and structural interactions rather
than assuming a single root cause.

## 6. Escalation Conditions

Stop and keep the machine out of service if vibration is accompanied by unusual
impacting noise, visible movement, a loose or damaged guard, smoke, a protective
trip, or suspected structural failure. Escalate a rising trend under comparable
conditions, uncertain sensor validity, or any need to access a hazardous area.
Only qualified personnel may decide whether diagnostic operation is permitted
under the actual site risk controls.

## 7. Verification After Maintenance

Document isolation, inspection findings, action, parts, instrument identity, and
authorization to return to service. A qualified person should collect a
post-maintenance measurement using the approved sensor location and method at a
controlled operating state. Compare with the machine-specific specification and a
valid baseline at comparable speed and load. Confirm that alarms do not recur and
that any relevant RPM, torque, or temperature observations remain explainable.
Do not use a universal vibration threshold from this synthetic document; actual
acceptance criteria must come from the equipment specification and site authority.
If the vibration persists, stop and reopen the investigation.

## 8. Related Documents

- [SOP-001 — Spindle Overheating](SOP-001-spindle-overheating.md): vibration
  accompanied by a thermal trend.
- [SOP-003 — Rotational Speed Instability](SOP-003-rotational-speed-instability.md):
  vibration coinciding with RPM fluctuation.
- [SOP-008 — Motor and Drive Faults](SOP-008-motor-and-drive-faults.md):
  electrical or drive alarms and changing load.
- [SOP-009 — Sensor and Signal Faults](SOP-009-sensor-and-signal-faults.md):
  questionable vibration measurements or signal quality.
