# Query pipeline example

Mode: offline; graph: fixture; model execution: hand-authored test fixture

## Question

What contributed to the wrong turn, and how did the crew respond?

## Answer with stable evidence IDs

An ambiguous taxi route instruction contributed to the wrong turn [E1] [UID:DEMO-001#T001]. The crew then stopped and requested clarification [E2] [UID:DEMO-001#T002].

## Retrieved evidence

- [E1] [UID:DEMO-001#T001] (incident_id=DEMO-001) Ambiguous taxi route instruction -> contributed to -> Wrong turn [Phase: Taxi] (Src: synthetic-note-01, sentence 1) (TID: T001)
- [E2] [UID:DEMO-001#T002] (incident_id=DEMO-001) Wrong turn -> was followed by -> Crew stopped and requested clarification [Phase: Taxi] (Src: synthetic-note-01, sentence 2) (TID: T002)

## Checks

```json
{
  "cited_keys": [
    "E1",
    "E2"
  ],
  "unknown_keys": [],
  "all_citations_resolve": true,
  "all_evidence_has_source": true,
  "interpretation": "Structural traceability checks only; not answer faithfulness or paper benchmark metrics."
}
```
