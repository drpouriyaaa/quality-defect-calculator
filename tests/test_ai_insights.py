import unittest

from ai_insights import collect_facts, expert_insights, llm_narrative
from seed_demo import seed
from store import Store
import os, tempfile


class AiInsightsTests(unittest.TestCase):
    def test_demo_story_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "demo.db")
            seed(db)
            store = Store(db)
            findings = expert_insights(collect_facts(store))
            titles = " ".join(f[1] for f in findings)
            self.assertIn("Paint_Shop", titles)
            self.assertTrue(any(f[0] == "critical" for f in findings))
            store.close()

    def test_empty_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "empty.db"))
            findings = expert_insights(collect_facts(store))
            self.assertEqual(len(findings), 1)
            store.close()

    def test_llm_disabled_without_key(self):
        os.environ.pop("KEYFIATPRO_AI_API_KEY", None)
        self.assertIsNone(llm_narrative({"has_data": False}))


if __name__ == "__main__":
    unittest.main()
