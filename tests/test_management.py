import tempfile
import unittest
from fastapi.testclient import TestClient
from aetherloom.server import create_app, add_user


class ManagementTests(unittest.TestCase):
    def test_policy_tokens_and_persistent_room(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d)
            for name,role in [('root','root'),('admin','admin'),('friend','player'),('other','player')]:
                add_user(app.state.store,name,'123456',role)
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as c:
                def login(name,password='123456'):
                    r=c.post('/api/login',json=dict(username=name,password=password))
                    self.assertEqual(r.status_code,200,r.text)
                    return {'Authorization':'Bearer '+r.json()['token']}
                root,admin,friend,other=[login(n) for n in ('root','admin','friend','other')]
                self.assertEqual(c.patch('/api/users/root',headers=root,json={'password':'abcdef'}).status_code,403)
                self.assertEqual(c.patch('/api/users/friend',headers=admin,json={'role':'admin'}).status_code,403)
                self.assertEqual(c.patch('/api/users/other',headers=friend,json={'username':'stolen'}).status_code,404)
                self.assertEqual(c.post('/api/users',headers=root,json=dict(username='short',password='12345')).status_code,400)
                room=c.post('/api/rooms',headers=friend,json=dict(name='共同存档',environment='1.20.1 Forge',world='我们的世界',instance_name='Infinite Random III')).json()['id']
                self.assertEqual(c.get('/api/rooms',headers=friend).json()[0]['instance_name'],'Infinite Random III')
                self.assertEqual(c.patch('/api/users/friend',headers=admin,json={'username':'renamed'}).status_code,200)
                self.assertEqual(c.get('/api/rooms',headers=friend).json()[0]['owner'],'renamed')
                self.assertEqual(c.delete('/api/users/renamed',headers=root).status_code,409)
                self.assertEqual(c.delete('/api/rooms/'+room,headers=friend).status_code,403)
                self.assertEqual(c.post('/api/rooms/'+room+'/join',headers=other).status_code,200)
                self.assertEqual(c.post('/api/rooms/'+room+'/members',headers=friend,json=dict(username='other',role='admin')).status_code,200)
                self.assertEqual(c.patch('/api/rooms/'+room,headers=other,json={'name':'改名世界'}).status_code,200)
                lease=c.post('/api/rooms/'+room+'/claim',headers=friend,json={}).json()
                self.assertEqual(c.delete('/api/rooms/'+room,headers=root).status_code,409)
                self.assertEqual(c.post('/api/rooms/'+room+'/commit',headers=friend,json=dict(token=lease['token'],epoch=lease['epoch'],parent=None,manifest={})).status_code,200)
                self.assertEqual(c.delete('/api/rooms/'+room,headers=root).status_code,200)
                self.assertEqual(c.get('/api/rooms',headers=friend).json()[0]['state'],'preremove')
                self.assertEqual(c.post('/api/rooms/'+room+'/restore-preremove',headers=friend).status_code,403)
                self.assertEqual(c.post('/api/rooms/'+room+'/restore-preremove',headers=admin).status_code,200)
                self.assertEqual(c.patch('/api/rooms/'+room,headers=root,json={'instance_name':''}).status_code,200)
                self.assertEqual(c.get('/api/rooms',headers=friend).json()[0]['instance_name'],'')
                self.assertEqual(c.delete('/api/rooms/'+room,headers=root).status_code,200)
                self.assertEqual(c.post('/api/rooms/'+room+'/purge',headers=root).status_code,200)
                self.assertEqual(c.get('/api/rooms',headers=friend).json(),[])
                self.assertEqual(c.patch('/api/users/renamed',headers=root,json={'password':'abcdef'}).status_code,200)
                self.assertEqual(c.get('/api/rooms',headers=friend).status_code,401)
                login('renamed','abcdef')
                self.assertEqual(c.delete('/api/users/renamed',headers=admin).status_code,200)
                self.assertEqual(c.post('/api/login',json=dict(username='renamed',password='abcdef')).status_code,401)
                self.assertTrue(c.get('/api/audit',headers=root).json())
                # Root counts as an enabled administrator, as in CraftLink.
                self.assertEqual(c.delete('/api/users/admin',headers=root).status_code,200)

    def test_self_service_name_budget_is_independent_of_password(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d);add_user(app.state.store,'friend','123456','player')
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as c:
                token=c.post('/api/login',json=dict(username='friend',password='123456')).json()['token']
                headers={'Authorization':'Bearer '+token}
                for index in range(1,6):
                    self.assertEqual(c.patch('/api/me',headers=headers,json={'username':f'friend{index}'}).status_code,200)
                self.assertEqual(c.patch('/api/me',headers=headers,json={'username':'friend6'}).status_code,429)
                self.assertEqual(c.patch('/api/me',headers=headers,json={'password':'abcdef'}).status_code,200)

    def test_expired_unpublished_room_can_be_deleted(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d);add_user(app.state.store,'owner','123456','player')
            add_user(app.state.store,'admin','123456','admin')
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as c:
                token=c.post('/api/login',json=dict(username='owner',password='123456')).json()['token']
                headers={'Authorization':'Bearer '+token}
                admin_token=c.post('/api/login',json=dict(username='admin',password='123456')).json()['token']
                admin={'Authorization':'Bearer '+admin_token}
                room=c.post('/api/rooms',headers=headers,json={'name':'abandoned upload'}).json()['id']
                lease=c.post('/api/rooms/'+room+'/claim',headers=headers,json={}).json()
                self.assertEqual(c.delete('/api/rooms/'+room,headers=headers).status_code,403)
                with app.state.store.connect() as db:db.execute('UPDATE rooms SET expires=0 WHERE id=?',(room,))
                self.assertEqual(c.delete('/api/rooms/'+room,headers=headers).status_code,403)
                self.assertEqual(c.delete('/api/rooms/'+room,headers=admin).status_code,200)
                self.assertEqual(c.post('/api/rooms/'+room+'/purge',headers=admin).status_code,200)
                self.assertEqual(c.post('/api/rooms/'+room+'/renew',headers=headers,json={k:lease[k] for k in ('token','epoch')}).status_code,404)
