import unittest
from unittest.mock import patch
from types import SimpleNamespace
from app.agent import answer, grounded_reply, NO_EVIDENCE

class GroundingTests(unittest.TestCase):
    def test_no_retrieval_skips_model(self):
        with patch("app.agent.search",return_value=[]), patch("app.agent.ChatOpenAI") as model:
            self.assertEqual(answer("火星补给",[],1),(NO_EVIDENCE,[]))
            model.assert_not_called()
    def test_weak_retrieval_skips_model(self):
        with patch("app.agent.search",return_value=[{"score":0.08}]), patch("app.agent.ChatOpenAI") as model:
            self.assertEqual(answer("防水等级",[],1)[0],NO_EVIDENCE)
            model.assert_not_called()
    def test_citations(self):
        docs=[{"chunk_id":"a","text":"普通现货通常付款后48小时内发货。"}]
        valid='{"claims":[{"text":"现货通常48小时内发货。","chunk_id":"a","quote":"通常付款后48小时内发货"}]}'
        self.assertNotEqual(grounded_reply(valid,docs),NO_EVIDENCE)
        for bad in ['普通回答', '{"claims":[]}',valid.replace('"a"','"fake"'),valid.replace('通常付款后48小时内发货','保证明天到货')]:
            self.assertEqual(grounded_reply(bad,docs),NO_EVIDENCE)
    def test_history_does_not_mask_unrelated_question(self):
        with patch("app.agent.search",return_value=[]) as search, patch("app.agent.ChatOpenAI"):
            answer("怎么种番茄",[SimpleNamespace(role="user",content="退货政策")],1)
            search.assert_called_once_with("怎么种番茄")
