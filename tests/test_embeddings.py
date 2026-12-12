import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
import numpy as np
from app import rag
class EmbeddingTests(unittest.TestCase):
    def test_semantic_ranking_cache_and_threshold(self):
        docs=[{"source":"a.md","chunk_id":"a","text":"退货运费由消费者承担"},{"source":"b.md","chunk_id":"b","text":"商品配送说明"}]
        fake=MagicMock()
        fake.embed_documents.return_value=[[1,0],[0,1]]
        fake.embed_query.return_value=[1,0]
        with tempfile.TemporaryDirectory() as folder, patch.object(rag,"CACHE",Path(folder)), patch.object(rag,"load_chunks",return_value=docs), patch.object(rag,"embedder",return_value=fake), patch.object(rag.settings,"rag_min_score",0.55):
            rag._index=None
            result=rag.search("寄回的快递钱谁掏")
            self.assertEqual(result[0]["chunk_id"],"a")
            rag._index=None
            rag.search("退货")
            fake.embed_documents.assert_called_once()
            fake.embed_query.return_value=[-1,-1]
            self.assertEqual(rag.search("不相关问题"),[])
            fake.embed_query.return_value=[1,0,0]
            with self.assertRaises(RuntimeError): rag.search("维度错误")
        rag._index=None
    def test_configuration_and_invalid_vectors(self):
        with patch.object(rag.settings,"embedding_api_key",""):
            with self.assertRaises(RuntimeError): rag.embedder()
        for vectors in [[[0,0]],[[float("nan"),1]]]:
            with self.assertRaises(RuntimeError): rag.normalize(vectors)
    def test_client_configuration(self):
        with patch.object(rag.settings,"embedding_api_key","test-not-real"):
            client=rag.embedder()
            self.assertFalse(client.check_embedding_ctx_length)
