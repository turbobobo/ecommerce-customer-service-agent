"""隔离临时库，无需真实密钥或网络。"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

folder = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + (Path(folder.name) / 'test.db').as_posix()
from fastapi.testclient import TestClient
from app.main import app, events
from app.database import SessionLocal, Message, engine
from app.security import password_hash, verify_password

class BusinessTests(unittest.TestCase):
    def test_permissions_handoff_and_history(self):
        with TestClient(app) as client:
            self.assertEqual(client.get('/sessions').status_code, 401)
            a = client.post('/auth/register', json={'username':'alice', 'password':'password123'})
            b = client.post('/auth/register', json={'username':'bob', 'password':'password456'})
            self.assertEqual(a.status_code, 201)
            ha={'Authorization':'Bearer '+a.json()['token']}
            hb={'Authorization':'Bearer '+b.json()['token']}
            self.assertEqual(client.post('/auth/login', json={'username':'alice','password':'incorrect'}).status_code,401)
            sid=client.post('/sessions',headers=ha).json()['session_id']
            self.assertEqual(client.get('/sessions',headers=ha).json(),[])
            self.assertEqual(client.get(f'/sessions/{sid}/messages',headers=hb).status_code,404)
            self.assertEqual(client.post('/chat',headers=hb,json={'session_id':sid,'message':'hello'}).status_code,404)
            self.assertEqual(client.get('/sessions',headers=hb).json(),[])
            self.assertNotEqual(client.get('/orders',headers=ha).json()[0]['id'],client.get('/orders',headers=hb).json()[0]['id'])
            with patch('app.main.settings.deepseek_api_key','test'), patch('app.main.answer',return_value=('政策答复',[{'source':'store.md'}])):
                response=client.post('/chat',headers=ha,json={'session_id':sid,'message':'支持退货吗'})
                self.assertEqual(response.status_code,200,response.text)
            history=client.get(f'/sessions/{sid}/messages',headers=ha).json()
            self.assertEqual(len(history),2)
            self.assertEqual(history[1]['sources'][0]['source'],'store.md')
            self.assertEqual(client.get('/sessions',headers=ha).json()[0]['title'],'支持退货吗')
            self.assertEqual(client.post(f'/sessions/{sid}/tickets',headers=hb,json={'summary':'test'}).status_code,404)
            t1=client.post(f'/sessions/{sid}/tickets',headers=ha,json={'summary':'需要人工'})
            t2=client.post(f'/sessions/{sid}/tickets',headers=ha,json={'summary':'再次点击'})
            self.assertEqual(t1.json()['ticket_id'],t2.json()['ticket_id'])
            self.assertEqual(client.get('/tickets',headers=hb).json(),[])
            self.assertEqual(client.post('/chat',headers=ha,json={'session_id':sid,'message':'继续'}).status_code,409)
            self.assertEqual(client.delete(f'/sessions/{sid}',headers=hb).status_code,404)
            self.assertEqual(client.delete(f'/sessions/{sid}',headers=ha).status_code,200)
            self.assertEqual(client.get('/sessions',headers=ha).json(),[])
            self.assertEqual(client.get('/tickets',headers=ha).json(),[])
            self.assertEqual(client.get(f'/sessions/{sid}/messages',headers=ha).status_code,404)
            self.assertEqual(client.delete(f'/sessions/{sid}',headers=ha).status_code,404)
            self.assertEqual(client.post('/auth/logout',headers=ha).status_code,200)
            self.assertEqual(client.get('/sessions',headers=ha).status_code,401)
    def test_password_and_rag(self):
        from app.rag import search
        stored=password_hash('password123')
        self.assertTrue(verify_password('password123',stored))
        self.assertFalse(verify_password('incorrect',stored))
        self.assertTrue(any('退货' in x['text'] for x in search('七天退货')))

def tearDownModule():
    engine.dispose()
    folder.cleanup()

if __name__ == '__main__':
    unittest.main()
