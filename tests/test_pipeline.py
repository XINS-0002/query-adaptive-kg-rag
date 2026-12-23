import copy
import json
import unittest
from pathlib import Path
from evidencekg.pipeline import run_pipeline, validate_case, FixtureClient, FixtureDriver, main
from unittest.mock import patch
from io import StringIO
from contextlib import redirect_stdout

class PipelineTests(unittest.TestCase):
    def setUp(self): self.case=json.loads(Path("examples/case.json").read_text())
    def test_end_to_end_fixture_and_citations(self):
        client=FixtureClient(self.case)
        r=run_pipeline(self.case, client=client)
        self.assertEqual(r["ranked_incidents"][0]["incident_id"],"DEMO-001")
        self.assertEqual(len(r["retrieved_edges"]),2)
        self.assertIn("[UID:DEMO-001#T001]",r["answer"])
        self.assertTrue(r["checks"]["all_citations_resolve"])
        self.assertTrue(r["checks"]["all_evidence_has_source"])
        self.assertEqual(client.calls["generation"],1)
    def test_missing_provenance_fails_before_execution(self):
        del self.case["triples"][0]["provenance_chapter"]
        with self.assertRaises(ValueError): validate_case(self.case)
    def test_unknown_type_is_rejected(self):
        self.case["triples"][0]["source_class"]="Unknown"
        with self.assertRaises(ValueError): validate_case(self.case)
    def test_duplicate_identity_is_rejected(self):
        self.case["triples"].append(copy.deepcopy(self.case["triples"][0]))
        with self.assertRaises(ValueError): validate_case(self.case)
    def test_new_offline_question_is_not_given_fixture_answer(self):
        with self.assertRaises(ValueError):run_pipeline(self.case,question="An unseen question")
    def test_fixture_matches_committed_expected_output(self):
        expected=json.loads(Path("examples/expected_run.json").read_text())
        self.assertEqual(run_pipeline(self.case),expected)

    def test_graph_query_uses_driver_parameters(self):
        class RecordingDriver(FixtureDriver):
            def session(inner):
                session=super().session()
                old=session.run
                def run(query, **params):
                    inner.query=query;inner.params=params
                    return old(query,**params)
                session.run=run
                return session
        driver=RecordingDriver(self.case["triples"])
        run_pipeline(self.case,driver=driver)
        self.assertIn("$iids",driver.query)
        self.assertNotIn("DEMO-001",driver.query)
        self.assertEqual(driver.params["iids"],["DEMO-001"])
    def test_cli_does_not_print_raw_provider_error(self):
        output=StringIO()
        with patch("sys.argv",["run_demo.py"]),patch("evidencekg.pipeline.run_pipeline",side_effect=RuntimeError("SENSITIVE_SENTINEL")),redirect_stdout(output):
            self.assertEqual(main(),1)
        self.assertNotIn("SENSITIVE_SENTINEL",output.getvalue())
