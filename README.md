# Studio Set Reset

Compare the props on a recording or photo set to a saved shot baseline before the next take. This offline planner turns manual measurements and observations into an ordered reset checklist. It distinguishes a confirmed missing object from one nobody could check.

## Run the synthetic demo

Python 3.10+; no dependencies or network access.

```sh
python3 studio_reset.py examples/interview-baseline.json examples/interview-snapshot.json
python3 -m unittest discover -s tests
```

In the demo, reposition the rug before restoring the guest chair. The table sits right at its allowed drift, so it does not need to move. A coaster and a cue card still need inspection for different reasons, and a spare clapper is not in the baseline. This example intentionally exits 1.

## Make a baseline and snapshot

Pick an origin and two perpendicular axes, and keep them constant between shots. Record a comparable reference point for each prop, such as a chair-leg mark or a table corner. No images, addresses, transforms, or camera coordinates are used.

- Baseline: `{"set":"interview-b","props":[...]}`. Each prop has `id`, `cm:[x,y]`, `tolerance_cm`, `priority` (1 is highest, 5 is lowest), and `after` (a list of prerequisite prop IDs, empty if none).
- Snapshot: `{"set":"interview-b","observations":[...]}`. Each observation has an `id` and `state`, one of `located` (requires `cm:[x,y]`), `absent` (confirmed missing), or `unobserved` (not inspectable). Omitted props are also undetermined, but the report distinguishes omission from an explicit unobserved record.
- Coordinates and tolerance are JSON numbers in centimeters, with up to three decimal places and magnitude at most 100,000. Tolerance is nonnegative and radial: exactly at the boundary passes. Exact decimal squared distance avoids rounding a borderline move. Output measurements use strings to preserve decimals.
- Set and prop IDs are case-sensitive short identifiers using ASCII letters, numbers, hyphens, and underscores. Inputs are UTF-8 JSON with a maximum of 1,500 records and 2 MB per file; up to 50 dependencies per prop. Duplicate IDs, missing prerequisites, dependency cycles, and malformed rows fail without a partial plan.

## Read the checklist

Each step specifies a status, evidence, an action, and the immediate prerequisites still in `blocked_by`. A higher-priority item does not jump ahead of its prerequisites. When multiple props are eligible, lower priority numbers come first, with ties ordered by ID. If a verified prop depends on an unresolved item, it stays in the checklist so the crew knows to recheck it after the prerequisite is resolved. A prop not in the baseline is flagged separately for review, never removal.

- **0:** baseline verified, no unexpected observations.
- **1:** reset or review still required. The JSON report was written.
- **2:** unreadable or invalid inputs.

The tool checks only the recorded reference point; it cannot see a prop, confirm orientation or clearance, measure lighting, or certify a safety-critical setup. It does not move equipment or edit source files.

MIT licensed.
