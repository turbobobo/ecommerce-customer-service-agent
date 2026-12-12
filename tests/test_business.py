"""隔离临时库，无需真实密钥或网络。"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

folder = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = os.environ.get('TEST_DATABASE_URL', 'sqlite:///' + (Path(folder.name) / 'test.db').as_posix())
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
    def test_after_sale_concurrency_and_staff(self):
        from concurrent.futures import ThreadPoolExecutor
        from app.database import Staff
        from app.security import current_user
        with TestClient(app) as client:
            result=client.post('/auth/register',json={'username':'buyer_test','password':'password123'})
            headers={'Authorization':'Bearer '+result.json()['token']}
            order=client.get('/orders',headers=headers).json()[0]['id']
            self.assertEqual(client.get('/staff/work',headers=headers).status_code,403)
            payload={'order_id':order,'reason':'申请退货','confirmed':True}
            with ThreadPoolExecutor(max_workers=4) as pool:
                responses=list(pool.map(lambda _: client.post('/after-sales',headers=headers,json=payload),range(4)))
            self.assertTrue(all(r.status_code==200 for r in responses),[r.text for r in responses])
            ids={r.json()['id'] for r in responses}
            self.assertEqual(len(ids),1)
            aid=ids.pop()
            from app.database import User
            from sqlalchemy import select
            with SessionLocal() as db:
                buyer=db.scalar(select(User).where(User.username=='buyer_test'))
                db.add(Staff(user_id=buyer.id));db.commit()
            review={'decision':'approved','reply':'演示审核通过，不执行退款'}
            with ThreadPoolExecutor(max_workers=2) as pool:
                responses=list(pool.map(lambda _: client.post(f'/staff/after-sales/{aid}/review',headers=headers,json=review),range(2)))
            self.assertEqual(sorted(r.status_code for r in responses),[200,409])
            self.assertEqual(client.get('/after-sales',headers=headers).json()[0]['status'],'approved')

    def test_line_returns_and_ticket_conversation(self):
        from concurrent.futures import ThreadPoolExecutor
        from datetime import datetime, timezone
        from sqlalchemy import select
        from app.database import User, Staff, OrderLine
        with TestClient(app) as client:
            result=client.post('/auth/register',json={'username':'line_buyer','password':'password123'})
            h={'Authorization':'Bearer '+result.json()['token']}
            oid=client.get('/orders',headers=h).json()[0]['id']
            with SessionLocal() as db:
                uid=db.scalar(select(User.id).where(User.username=='line_buyer'))
                db.add(Staff(user_id=uid))
                for suffix in ['A','B']:
                    db.add(OrderLine(id=oid+suffix,order_id=oid,name='demo',quantity=2,reserved=0,price_cents=100,received_at=datetime.now(timezone.utc).replace(tzinfo=None),returnable=True))
                db.commit()
            payload={'line_id':oid+'A','quantity':2,'reason':'不合适','confirmed':True,'request_key':'same-key-123'}
            with ThreadPoolExecutor(max_workers=4) as pool:
                responses=list(pool.map(lambda _:client.post('/returns',headers=h,json=payload),range(4)))
            self.assertTrue(all(r.status_code==200 for r in responses),[r.text for r in responses])
            self.assertEqual(len({r.json()['id'] for r in responses}),1)
            rid=responses[0].json()['id']
            changed=dict(payload,quantity=1)
            self.assertEqual(client.post('/returns',headers=h,json=changed).status_code,409)
            self.assertEqual(client.post('/returns',headers=h,json=dict(payload,request_key='different-key')).status_code,409)
            self.assertEqual(client.post('/staff/returns/'+rid+'/review',headers=h,json={'decision':'rejected','reply':'补充说明后重提'}).status_code,200)
            self.assertEqual(client.post('/returns',headers=h,json=dict(payload,request_key='retry-after-reject')).status_code,200)
            self.assertEqual(client.post('/returns',headers=h,json=dict(payload,line_id=oid+'B',request_key='other-line-key')).status_code,200)
            sid=client.post('/sessions',headers=h).json()['session_id']
            tid=client.post(f'/sessions/{sid}/tickets',headers=h,json={'summary':'测试人工沟通'}).json()['ticket_id']
            self.assertEqual(client.post(f'/staff/tickets/{tid}/reply',headers=h,json={'reply':'请补充'}).status_code,403)
            self.assertEqual(client.post(f'/staff/tickets/{tid}/claim',headers=h).status_code,200)
            self.assertEqual(client.post(f'/staff/tickets/{tid}/claim',headers=h).status_code,409)
            self.assertEqual(client.post(f'/staff/tickets/{tid}/reply',headers=h,json={'reply':'请补充'}).status_code,200)
            self.assertEqual(client.post(f'/tickets/{tid}/message',headers=h,json={'reply':'已补充'}).status_code,200)
            self.assertEqual(client.post(f'/staff/tickets/{tid}/reply',headers=h,json={'reply':'已解决','close':True}).status_code,200)
            self.assertEqual(client.post(f'/tickets/{tid}/reopen',headers=h).status_code,200)

    def test_password_and_rag(self):
        from app.rag import search
        stored=password_hash('password123')
        self.assertTrue(verify_password('password123',stored))
        self.assertFalse(verify_password('incorrect',stored))
        from app.rag import load_chunks
        self.assertTrue(any('退货' in x['text'] for x in load_chunks()))

def tearDownModule():
    engine.dispose()
    folder.cleanup()

if __name__ == '__main__':
    unittest.main()
