"""Generate the synthetic dataset: SOP documents, an incident database, an ontology,
retrieval questions and golden evaluation cases.

Run from the repo root:  python scripts/make_data.py
The output is deterministic (fixed seed), so the committed data can be regenerated exactly.
"""

from __future__ import annotations

import json
import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qagent.domain import severity_from_rules, should_escalate  # noqa: E402

DATA = ROOT / "data"
SEED = 7

# --------------------------------------------------------------------------- SOPs
# (id, title, kind, key, applies_to_parts, symptoms, steps)
SOPS = [
    ("SOP-001", "Scratch inspection and surface rework", "defect", "scratch",
     ["remote_casing", "display_lens"],
     "Visible scratches, scuffs or abrasion marks on cosmetic surfaces. Usually caused by "
     "conveyor contact, fixture burrs or stacking parts without separators.",
     ["Inspect under 1000 lux at 30 cm against the cosmetic limit sample.",
      "Classify the scratch as A-surface or B-surface using the zone map.",
      "Polish A-surface scratches shorter than 5 mm with grade 3000 compound.",
      "Reject scratches longer than 5 mm on the display lens.",
      "Check conveyor guides and fixtures for burrs; log findings.",
      "Add foam separators if parts were stacked."]),
    ("SOP-002", "Dent assessment and casing replacement", "defect", "dent",
     ["remote_casing", "battery_cover"],
     "Dents, dimples or pressed-in deformation on plastic housings, typically from impact "
     "during handling, packing pressure or a misadjusted press-fit station.",
     ["Measure dent depth with the dial gauge.",
      "Accept dents under 0.2 mm on B-surfaces only.",
      "Replace the casing for any dent on an A-surface.",
      "Check press-fit station force against the setting sheet.",
      "Review packing method and carton compression."]),
    ("SOP-003", "Misalignment and offset correction", "defect", "misalignment",
     ["button_panel", "display_lens", "label_sticker"],
     "Parts that sit offset, skewed, crooked or not seated straight relative to the housing, "
     "for example a button panel offset by more than 0.5 mm or a lens off-centre.",
     ["Measure the offset with the go/no-go alignment gauge.",
      "Re-seat the part using the alignment jig.",
      "Verify locating pins and jig wear.",
      "If buttons stick after re-seating, treat as a functional failure.",
      "Re-inspect the next 20 units from the same station."]),
    ("SOP-004", "Missing component handling", "defect", "missing_component",
     ["pcb_main", "button_panel"],
     "A screw, rubber key, capacitor or other component that is not populated or not fitted. "
     "Often traced to feeder empties, pick-and-place errors or skipped assembly steps.",
     ["Quarantine the affected units.",
      "Check the feeder and reel log for empties at the time of build.",
      "Review the pick-and-place program for skipped references.",
      "Fit the missing component at the rework bench and re-test.",
      "Run a 100% check on the lot if more than one unit is affected."]),
    ("SOP-005", "Solder bridge rework on PCB assemblies", "defect", "solder_bridge",
     ["pcb_main"],
     "Solder bridges, shorts between adjacent pins or pads, or excess solder joining leads "
     "after reflow. Can cause a short circuit or a board that does not power on.",
     ["Confirm the bridge under the microscope at 10x.",
      "Remove excess solder with flux and desoldering braid at 330 C.",
      "Inspect neighbouring joints for damage.",
      "Run the in-circuit test after rework.",
      "Check stencil aperture, paste volume and reflow profile; log the board serial."]),
    ("SOP-006", "Crack containment and fracture analysis", "defect", "crack",
     ["remote_casing", "display_lens", "battery_cover"],
     "Cracks, fractures or splits in housings, lenses or covers. Cracked battery covers can "
     "leave a sharp edge and are treated as a safety risk.",
     ["Stop shipment of the affected lot.",
      "Photograph the crack and record its location.",
      "Check for a sharp edge; if present, escalate as critical.",
      "Inspect moulding gate and ejector marks for stress.",
      "Send samples for material and moulding parameter review."]),
    ("SOP-007", "Discoloration and surface finish deviation", "defect", "discoloration",
     ["remote_casing", "button_panel"],
     "Yellowing, faded patches, stains or colour that does not match the master sample. "
     "Usually from resin lot variation, moulding temperature or UV exposure in storage.",
     ["Compare against the colour master sample in the light booth.",
      "Measure Delta E with the colorimeter; reject above 1.5.",
      "Check the resin lot and dryer temperature log.",
      "Segregate parts by moulding date.",
      "Inform the supplier if the resin lot is the cause."]),
    ("SOP-008", "Label error correction", "defect", "label_error",
     ["label_sticker"],
     "Wrong model number, incorrect batch code, barcode that does not scan or other print "
     "content errors on labels.",
     ["Scan the barcode with the verifier and grade it.",
      "Compare the printed text with the work order.",
      "Remove wrong labels and reprint from the correct template.",
      "Lock the print template after correction.",
      "Check all units printed since the last good label."]),
    ("SOP-009", "Remote casing handling", "part", "remote_casing", ["remote_casing"],
     "Handling rules for top and bottom casings from moulding to final assembly.",
     ["Handle casings with lint-free gloves.",
      "Store in trays with separators, maximum 4 layers.",
      "Inspect A-surfaces at incoming and before assembly."]),
    ("SOP-010", "Button panel assembly checks", "part", "button_panel", ["button_panel"],
     "Assembly and test checks for the rubber key mat and button panel.",
     ["Verify every key is present before closing the housing.",
      "Press-test each button for travel and click feel.",
      "Check panel seating with the alignment gauge."]),
    ("SOP-011", "Main PCB handling and ESD control", "part", "pcb_main", ["pcb_main"],
     "ESD and handling rules for the main printed circuit board.",
     ["Wear a grounded wrist strap at all PCB stations.",
      "Carry boards in ESD-safe racks only.",
      "Run the functional test before housing assembly."]),
    ("SOP-012", "Battery cover fit and safety checks", "part", "battery_cover", ["battery_cover"],
     "Fit and safety checks for the battery compartment cover.",
     ["Check latch engagement and removal force.",
      "Inspect for sharp edges and cracks after moulding.",
      "Any battery swelling or burn smell is a safety stop: escalate immediately."]),
    ("SOP-013", "Display lens cleaning and handling", "part", "display_lens", ["display_lens"],
     "Cleaning, protective film and handling rules for the display lens.",
     ["Keep the protective film on until final assembly.",
      "Clean with IPA wipes only.",
      "Inspect for scratches and centring after fitting."]),
    ("SOP-014", "Label printing and application", "part", "label_sticker", ["label_sticker"],
     "Printing, verification and application of product labels.",
     ["Print from the locked template linked to the work order.",
      "Verify the first label of every batch.",
      "Apply labels using the positioning fixture."]),
    ("SOP-015", "Severity classification matrix", "general", "severity", [],
     "How to rate the severity of a quality incident.",
     ["Critical: any safety risk, such as battery swelling, burn smell, overheating, a sharp "
      "edge or an exposed wire.",
      "High: a functional failure (does not power on, button not working, no response, "
      "short circuit, intermittent fault) or 50 or more units affected.",
      "Medium: 10 to 49 units affected with a cosmetic defect only.",
      "Low: fewer than 10 units affected with a cosmetic defect only."]),
    ("SOP-016", "Containment and line stop", "general", "containment", [],
     "Immediate containment actions when a defect is found on the line.",
     ["Tag and quarantine suspect units.",
      "Stop the line for any critical incident.",
      "Check WIP and finished goods from the same lot."]),
    ("SOP-017", "Root cause analysis using 5-Why", "general", "root_cause", [],
     "Method for finding the root cause of recurring defects.",
     ["Form a team with production, quality and maintenance.",
      "Ask why repeatedly until a process cause is found.",
      "Verify the root cause by reproducing or removing it.",
      "Record corrective and preventive actions."]),
    ("SOP-018", "Escalation to the quality manager", "general", "escalation", [],
     "When and how to escalate a quality incident.",
     ["Escalate every high and critical incident within 1 hour.",
      "Include photos, quantity, lot number and containment status.",
      "The quality manager decides on line stop and customer notification."]),
    ("SOP-019", "Rework and re-inspection", "general", "rework", [],
     "General rules for reworking units and re-inspecting them.",
     ["Rework only at the designated rework bench.",
      "Re-inspect 100% of reworked units.",
      "Record the rework in the unit traveller."]),
    ("SOP-020", "Scrap disposal and records", "general", "scrap", [],
     "How to scrap rejected units and keep records.",
     ["Mark scrapped units with a red tag.",
      "Record the reason and quantity in the scrap log.",
      "Dispose of PCBs through the e-waste vendor."]),
]

# --------------------------------------------------------------------- incidents
TEMPLATES = {
    "scratch": ["Visible scratches on the {part} surface after final assembly",
                "Scuff marks across the {part}, looks like abrasion from the conveyor",
                "Surface scratch found on the {part} during the visual check"],
    "dent": ["Small dent on the {part} near the corner",
             "Pressed-in deformation on the {part} after packing",
             "Dimple on the {part}, looks like impact damage"],
    "misalignment": ["The {part} is offset from the housing by about 1 mm",
                     "{part} sits skewed and is not seated straight",
                     "{part} is off-centre compared with the drawing"],
    "missing_component": ["Screw missing on the {part}",
                          "Component not populated at C12 on the {part}",
                          "Rubber key not fitted on the {part}"],
    "solder_bridge": ["Solder bridge between adjacent pins of U3 on the {part}",
                      "Excess solder joining two leads on the {part} after reflow",
                      "Bridged pads near the connector on the {part}"],
    "crack": ["Crack along the edge of the {part}",
              "Fracture line near the latch of the {part}",
              "The {part} is split near the screw boss"],
    "discoloration": ["Yellowing on the {part} compared with the master sample",
                      "Faded patches and uneven colour on the {part}",
                      "Colour mismatch and stain on the {part}"],
    "label_error": ["Wrong model number printed on the {part}",
                    "Barcode on the {part} does not scan",
                    "Incorrect batch code printed on the {part}"],
}
DEFECT_PARTS = {s[3]: s[4] for s in SOPS if s[2] == "defect"}
EXTRA = {  # optional add-on phrases that change severity
    "missing_component": ["button not working"],
    "solder_bridge": ["short circuit", "does not power on"],
    "crack": ["sharp edge"],
    "misalignment": ["button not working"],
    "dent": ["battery swelling"],
}
LINES = ["Line A", "Line B", "Line C"]
STAGES = ["incoming", "assembly", "final inspection", "packing"]


def write_sops() -> None:
    out = DATA / "sops"
    out.mkdir(parents=True, exist_ok=True)
    for sop_id, title, kind, key, parts, symptoms, steps in SOPS:
        applies = ", ".join(parts) if parts else "all parts"
        lines = [f"# {sop_id}: {title}", "", f"Type: {kind}", f"Applies to: {applies}", "",
                 "## Scope", "", symptoms, "", "## Procedure", ""]
        lines += [f"{i}. {s}" for i, s in enumerate(steps, 1)]
        lines += ["", "## Records", "",
                  f"Record the incident ID, lot number and actions taken against {sop_id}.", ""]
        (out / f"{sop_id}.md").write_text("\n".join(lines))


def make_incidents(rng: random.Random) -> list[dict]:
    rows = []
    n = 1
    for defect, parts in DEFECT_PARTS.items():
        for i in range(18):
            part = parts[i % len(parts)]
            text = rng.choice(TEMPLATES[defect]).format(part=part.replace("_", " "))
            text = text[0].upper() + text[1:]
            if defect in EXTRA and rng.random() < 0.3:
                text += f"; {rng.choice(EXTRA[defect])} reported"
            qty = rng.choice([1, 2, 4, 7, 12, 18, 25, 40, 55, 80, 120])
            rows.append({
                "incident_id": f"INC-{n:04d}",
                "reported_on": f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}",
                "line": rng.choice(LINES),
                "stage": rng.choice(STAGES),
                "part": part,
                "description": text,
                "qty_affected": qty,
                "qa_label": defect,  # ground truth, never returned to the agent
            })
            n += 1
    rng.shuffle(rows)
    return rows


def write_db(rows: list[dict]) -> None:
    db = DATA / "defects.db"
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE incidents (incident_id TEXT PRIMARY KEY, reported_on TEXT, line TEXT, "
        "stage TEXT, part TEXT, description TEXT, qty_affected INTEGER, qa_label TEXT)")
    con.executemany(
        "INSERT INTO incidents VALUES (:incident_id, :reported_on, :line, :stage, :part, "
        ":description, :qty_affected, :qa_label)", rows)
    con.commit()
    con.close()


def write_ontology() -> None:
    q = "http://example.org/quality#"
    lines = [f"@prefix q: <{q}> .", "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .", ""]
    for sop_id, title, kind, key, parts, _, _ in SOPS:
        sid = sop_id.replace("-", "_")
        lines.append(f'q:{sid} a q:SOP ; rdfs:label "{sop_id}: {title}" ; q:sopId "{sop_id}" .')
        if kind == "defect":
            lines.append(f"q:{key} a q:DefectType ; q:handledBy q:{sid} .")
            for p in parts:
                lines.append(f"q:{key} q:affects q:{p} .")
        elif kind == "part":
            lines.append(f"q:{key} a q:Part ; q:handledBy q:{sid} .")
        else:
            lines.append(f'q:{sid} q:role "{key}" .')
    # Severity rules: which general SOPs every incident of a severity must follow.
    lines += ["", "q:high q:requires q:SOP_018 .", "q:critical q:requires q:SOP_018 .",
              "q:critical q:requires q:SOP_016 ."]
    (DATA / "ontology.ttl").write_text("\n".join(lines) + "\n")


def write_golden(rows: list[dict], rng: random.Random) -> None:
    defect_sop = {s[3]: s[0] for s in SOPS if s[2] == "defect"}
    by_type: dict[str, list[dict]] = {}
    for r in rows:
        by_type.setdefault(r["qa_label"], []).append(r)
    cases = []
    for defect in sorted(by_type):
        for r in rng.sample(by_type[defect], 5):
            sev = severity_from_rules(r["description"], r["qty_affected"])
            cases.append({
                "case_id": f"G-{len(cases) + 1:03d}",
                "incident_id": r["incident_id"],
                "expected_defect_type": defect,
                "expected_severity": sev,
                "must_cite_any": [defect_sop[defect]],
                "expected_escalate": should_escalate(sev),
            })
    with open(DATA / "golden_cases.jsonl", "w") as f:
        for c in cases:
            f.write(json.dumps(c) + "\n")


def write_retrieval_questions() -> None:
    qs = [
        ("How do I polish a small scratch on the casing?", "SOP-001"),
        ("Scuff marks from the conveyor on the lens, what should I check?", "SOP-001"),
        ("How deep can a dent be before we replace the casing?", "SOP-002"),
        ("Battery cover is pressed in after packing, what is the procedure?", "SOP-002"),
        ("Button panel sits skewed, how do I re-seat it?", "SOP-003"),
        ("Lens is off-centre by about 1 mm, how do I correct it?", "SOP-003"),
        ("A screw was not fitted, what do we check in the feeder log?", "SOP-004"),
        ("Capacitor not populated after pick and place, what next?", "SOP-004"),
        ("How do I remove a solder bridge between two pins?", "SOP-005"),
        ("Board does not power on after reflow, pads look joined", "SOP-005"),
        ("What to do with a fractured housing?", "SOP-006"),
        ("Battery cover split with a sharp edge", "SOP-006"),
        ("Casing looks yellow compared with the master sample", "SOP-007"),
        ("What Delta E value means reject for colour?", "SOP-007"),
        ("Barcode does not scan on the label", "SOP-008"),
        ("Wrong model number printed, how do we reprint?", "SOP-008"),
        ("How many layers of casings can be stacked in a tray?", "SOP-009"),
        ("How do I press-test each button?", "SOP-010"),
        ("What ESD precautions apply to the main board?", "SOP-011"),
        ("How do I check battery cover latch force?", "SOP-012"),
        ("Which wipes can I use to clean the display lens?", "SOP-013"),
        ("Who verifies the first label of a batch?", "SOP-014"),
        ("How do I decide whether an incident is high or medium severity?", "SOP-015"),
        ("When must we stop the line?", "SOP-016"),
        ("How do we run a 5-Why analysis?", "SOP-017"),
        ("How quickly must a critical incident be escalated?", "SOP-018"),
        ("Where can units be reworked and how are they re-inspected?", "SOP-019"),
        ("How do we dispose of scrapped PCBs?", "SOP-020"),
        ("Burn smell from the battery compartment, how severe is it?", "SOP-015"),
        ("Who decides on customer notification?", "SOP-018"),
    ]
    with open(DATA / "retrieval_questions.jsonl", "w") as f:
        for i, (question, sop) in enumerate(qs, 1):
            f.write(json.dumps({"qid": f"R-{i:03d}", "question": question,
                                "expected_sop": sop}) + "\n")


def main() -> None:
    rng = random.Random(SEED)
    DATA.mkdir(exist_ok=True)
    write_sops()
    rows = make_incidents(rng)
    write_db(rows)
    write_ontology()
    write_golden(rows, rng)
    write_retrieval_questions()
    print(f"Wrote {len(SOPS)} SOPs, {len(rows)} incidents, ontology, golden cases and "
          f"retrieval questions to {DATA}")


if __name__ == "__main__":
    main()
