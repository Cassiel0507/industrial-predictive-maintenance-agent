---
document_id: SOP-004
title: Excessive Torque
document_type: troubleshooting_sop
equipment_type: generic industrial rotating machinery
revision: "1.0"
status: synthetic_demonstration
language: en
synthetic: true
fault_codes:
  - ERR-306
keywords:
  - excessive torque
  - mechanical overload
  - rotational speed
  - estimated mechanical power
  - tool condition
  - abnormal resistance
---

# SOP-004 — Excessive Torque

> **Synthetic demonstration content — not an authoritative procedure.** This
> fictional SOP exists only for a portfolio and retrieval demonstration. Do not
> use it to operate, diagnose, or repair real equipment. Follow the actual
> equipment documentation, approved site procedures, and qualified-person rules.

## 1. Purpose and Scope

Use this guide when a generic rotating machine reports a torque alarm, elevated
load, unexpected motor effort, or a change in process behavior that may be
consistent with excess resistance. The project-specific code `ERR-306` is a
simulated retrieval label; it is not a real manufacturer code or an industry
standard. This SOP organizes evidence gathering and referral. It does not define
torque limits, machine capacities, cutting parameters, or mechanical repair
instructions.

AI4I 2020 includes torque [Nm] and rotational speed [rpm] as independent
point-wise observations, plus tool wear and other sensor features. It has no
continuous machine history or identity. A torque value is not by itself a
diagnosis, and consecutive file rows must not be interpreted as a load trend. A
derived estimated mechanical power may be calculated from representative torque
and rotational speed using \(P = \tau \times 2\pi \times \mathrm{RPM}/60\).
This is a mathematical estimate under assumptions about the measurements; it is
not a separate observed power channel and does not prove a motor or spindle fault.

## 2. Symptoms and Detection

Relevant observations can include a load or torque alarm, increasing torque under
a comparable process condition, unexpected RPM reduction, a drive current warning,
poor process finish, tool damage, or a protective stop. Record whether torque is
measured, estimated by a drive, or inferred by an application. Include units,
timestamp, process phase, speed, tool or workpiece context, alarm text, and recent
changes.

Compare values only with the applicable machine specification or a baseline from
a comparable cycle. For example, an illustrative record might show higher torque
alongside lower RPM during a changed engagement; that combination warrants
investigation but does not establish a jam. A calculated power estimate may rise
or fall depending on both torque and speed. It should not be read as a direct
measurement if one input is stale, scaled incorrectly, or not synchronized.

## 3. Possible Causes

- **Mechanical:** binding, excessive friction, misalignment, damaged bearings, or
  another restriction in the driven mechanism.
- **Tool or workpiece:** worn, damaged, unsuitable, or incorrectly presented
  tooling; changed material or engagement; a workpiece condition outside the
  approved process.
- **Operational:** an altered cycle, feed, speed, or load demand that is not
  comparable with the reference condition.
- **Electrical or drive-related:** current limitation, motor or drive fault, a
  control issue, or an inaccurate torque estimate.
- **Instrumentation:** sensor drift, incorrect units or scaling, a stale signal,
  or misalignment between recorded torque and speed values.

## 4. Troubleshooting Procedure

1. **Protect people and equipment.** Follow the site alarm response and stop-work
   rules. If a protective trip occurs, the machine stalls, unusual noise or heat
   appears, or the process becomes uncontrolled, stop using the approved method.
   Do not repeatedly restart to see whether the alarm clears.
2. **Record the operating context.** Capture torque or load indication, RPM,
   process phase, tool and workpiece identifiers where permitted, alarm text, and
   the exact source of each value. Note whether the symptom followed a change in
   tooling, setup, material, or program.
3. **Check the approved process reference.** Compare the current operation with
   its authorized setup and machine-specific operating limits. A deviation may
   explain the load but must be reviewed by the responsible process owner; do not
   improvise a new feed or speed.
4. **Review measurement consistency.** A qualified person should check units,
   scaling, timestamps, and whether speed and torque represent the same interval.
   If the values conflict with other indications, investigate the signal before
   treating the estimated power as meaningful.
5. **Inspect possible resistance safely.** Qualified maintenance staff may check
   for mechanical binding, tool condition, or workpiece issues only after approved
   isolation and lockout/tagout when access exposes hazards. Record direct
   evidence and distinguish it from suspected causes.
6. **Route unresolved cases.** A process specialist, maintenance technician, or
   drive engineer should review the evidence when load remains high, a component
   is damaged, or torque and speed disagree with expected behavior.

## 5. Recommended Corrective Actions

**Operator-level checks** are limited to recording readings and alarms, confirming
the authorized work order or process recipe, and reporting tool or workpiece
changes. Operators must not reach into the machine, clear a jam, or alter
unapproved process settings.

**Qualified maintenance actions** may include inspecting the mechanism under
isolation, verifying measurement channels, and replacing a damaged part or tool
according to the actual equipment and tooling documentation. Recheck alignment
and guarding through approved procedures after work.

**Process or engineering actions** may include reviewing the authorized process
window, examining load-versus-speed evidence, validating the drive's torque
estimate, or investigating recurring material effects. No action is guaranteed
to resolve the fault; document why it was chosen and how it will be verified.

## 6. Escalation Conditions

Keep the machine out of service after a protective trip, uncontrolled stall,
smoke, burning odor, suspected jam, damaged tool, or repeated unexplained overload.
Escalate when measured values disagree, a machine-specific limit is unknown, or
the suspected cause requires electrical, mechanical, or process-specialist work.
Never defeat overload protection or restart solely to collect another reading.

## 7. Verification After Maintenance

Document the original symptom, measurement sources, inspection findings, action,
authorization, and parts or process references. A qualified person should perform
an approved controlled check, compare torque and RPM at a comparable operating
condition, and verify that alarms and process quality remain acceptable under the
actual specification. If estimated mechanical power is used, retain its inputs
and calculation method and label it as derived. This SOP provides no universal
torque or power acceptance limit. Stop and escalate if abnormal loading returns.

## 8. Related Documents

- [SOP-003 — Rotational Speed Instability](SOP-003-rotational-speed-instability.md):
  speed response under load.
- [SOP-005 — Tool Wear and Replacement](SOP-005-tool-wear-and-replacement.md):
  tooling condition and wear observations.
- [SOP-008 — Motor and Drive Faults](SOP-008-motor-and-drive-faults.md):
  drive alarms and load indications.
- [SOP-009 — Sensor and Signal Faults](SOP-009-sensor-and-signal-faults.md):
  torque, RPM, or derived-value quality.
