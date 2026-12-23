import unittest
from evidencekg.core import LexicalRetriever, stable_uid, normalize_uid, extract_used_evidence_keys
from evidencekg.pipeline import citation_checks

class CoreTests(unittest.TestCase):
    def test_identifier_whitespace_and_case_normalization(self):
        self.assertEqual(stable_uid(" Flight  A "), stable_uid("flight a"))
        self.assertNotEqual(stable_uid("flight a"), stable_uid("flight b"))
    def test_evidence_keys_preserve_first_use(self):
        self.assertEqual(extract_used_evidence_keys("E2 supports this; E1 and E2."), ["E2", "E1"])
    def test_normalize_legacy_evidence_mapping(self):
        self.assertEqual(normalize_uid({"evidence_uid": " id-1 "}), "id-1")
        self.assertIsNone(normalize_uid({"unknown": "id"}))
    def test_empty_and_unmatched_queries_abstain(self):
        r=LexicalRetriever();r.add_docs([{"incident_id":"demo", "text":"taxi instruction"}])
        self.assertEqual(r.search(""), [])
        self.assertEqual(r.search("medical"), [])
    def test_retrieval_prefers_relevant_document(self):
        r=LexicalRetriever();r.add_docs([{"incident_id":"one", "text":"taxi route ambiguity"}, {"incident_id":"two", "text":"maintenance check"}])
        self.assertEqual(r.search("taxi route")[0]["incident_id"], "one")
    def test_unknown_citation_is_not_accepted(self):
        self.assertFalse(citation_checks("A claim [E9]", {"E1": {"provenance_chapter": "fixture"}})["all_citations_resolve"])

if __name__ == "__main__": unittest.main()
