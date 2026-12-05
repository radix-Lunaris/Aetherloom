import base64,io,json,os,tempfile,unittest,uuid
from pathlib import Path
from types import SimpleNamespace
from aetherloom.game_accounts import GameAccounts,GameAuth,dpapi,ISSUER,profile
from aetherloom.environment import encode,decode,authentication
from aetherloom.process_log import collect

ID='81f14300fbc14a4688f00d90db478198'

class AccountTests(unittest.TestCase):
    def test_littleskin_names_and_uuid_lookup_do_not_use_offline_name_rules(self):
        self.assertEqual(profile({'name':'测试-角色','id':ID})['name'],'测试-角色')
        with self.assertRaises(ValueError):profile({'name':'bad/name','id':ID})
        from aetherloom.bridge_control import BridgeControl
        from aetherloom.launcher import offline_uuid
        import urllib.request
        with tempfile.TemporaryDirectory() as directory:
            control=BridgeControl(Path(directory)/'world',offline_uuid('Host'))
            try:
                control.register_peer({'name':'LS'+ID[:14],'uuid':ID,'actor':'member'})
                endpoint=json.loads(control.config.read_text())['endpoint']+'/identity/by-uuid/'+ID
                query=urllib.request.Request(endpoint,headers={'Authorization':'Bearer '+control.token})
                with urllib.request.urlopen(query) as response:self.assertEqual(uuid.UUID(json.load(response)['uuid']).hex,ID)
            finally:control.close()

    def test_role_selection_refresh_identity_and_logout(self):
        selected={'name':'Guest','id':ID};calls=[]
        def api(path,body=None):
            calls.append((path,body))
            if path=='':return {'skinDomains':['littleskin.cn'],'signaturePublickey':'test-public-key'}
            if path.endswith('authenticate'):return {'accessToken':'first-secret','clientToken':'client-secret','availableProfiles':[selected]}
            if path.endswith('refresh'):return {'accessToken':'rotated-secret','clientToken':'client-secret','selectedProfile':selected}
            if path.endswith('invalidate'):return {}
            raise AssertionError(path)
        # Test codec only; Windows DPAPI is exercised separately below.
        def codec(data,decrypt=False):return bytes(b^0xa5 for b in data)
        with tempfile.TemporaryDirectory() as directory:
            accounts=GameAccounts(directory,api,codec)
            result,profiles=accounts.login('email','password-never-stored')
            key=accounts.add(result,profiles[0]);auth=accounts.refresh(key,'Guest',ID)
            self.assertEqual(auth.uuid,ID);self.assertNotIn('rotated-secret',repr(auth))
            raw=accounts.path.read_bytes()
            for secret in (b'first-secret',b'rotated-secret',b'password-never-stored'):self.assertNotIn(secret,raw)
            reloaded=GameAccounts(directory,api,codec);self.assertEqual(reloaded.public(key),selected)
            with self.assertRaisesRegex(ValueError,'绑定不同'):reloaded.refresh(key,'Other',ID)
            with self.assertRaises(ValueError):GameAuth('Guest',ID,'token',{},issuer='https://untrusted.invalid')
            accounts.remove(key);self.assertNotIn(key,accounts.rows)

    @unittest.skipUnless(os.name=='nt','Windows credential encryption')
    def test_current_user_dpapi_roundtrip(self):
        secret=b'private-test-token';encrypted=dpapi(secret)
        self.assertNotIn(secret,encrypted);self.assertEqual(dpapi(encrypted,True),secret)

    def test_room_policy_does_not_change_game_environment_or_merge_identities(self):
        environment={'minecraft':'1.20.1','loader':'forge','loader_version':'47.4.22'}
        external=encode(dict(environment,authentication='littleskin'))
        self.assertEqual(decode(external),environment);self.assertEqual(authentication(external),'littleskin')
        self.assertEqual(authentication('1.20.1 Forge47.4.22'),'offline')

    def test_managed_save_uuid_is_independent_of_littleskin_role(self):
        from aetherloom.launcher import offline_uuid
        from aetherloom.shared_session import SharedSession
        session = SharedSession.__new__(SharedSession)
        session.binding = {'name':'radix','uuid':ID,'game_account':'account'}
        self.assertEqual(session.save_uuid(), ID)
        session.binding['save_uuid'] = offline_uuid('radix')
        self.assertNotEqual(session.save_uuid(), ID)
        self.assertEqual(session.save_uuid(), offline_uuid('radix'))

    def test_signed_skin_lookup_uses_provider_uuid_and_rejects_mismatched_payload(self):
        from aetherloom.game_accounts import skin_property
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.asymmetric import padding,rsa
        data = {'profileId': ID, 'textures': {'SKIN': {'url': 'https://littleskin.cn/texture/example'}}}
        private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        value = base64.b64encode(json.dumps(data).encode()).decode()
        signature = base64.b64encode(private.sign(value.encode(),padding.PKCS1v15(),hashes.SHA1())).decode()
        metadata={'skinDomains':['littleskin.cn'],'signaturePublickey':private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()}
        def api(path, *, timeout):
            self.assertEqual(path, '/sessionserver/session/minecraft/profile/'+ID+'?unsigned=false')
            self.assertEqual(timeout, 4)
            return {'id': ID, 'properties': [{'name': 'textures','value': value,'signature': signature}]}
        texture = skin_property(ID, api, metadata)
        self.assertTrue(texture.endswith('.'+signature))
        data['profileId'] = uuid.uuid4().hex
        value = base64.b64encode(json.dumps(data).encode()).decode()
        signature = base64.b64encode(private.sign(value.encode(),padding.PKCS1v15(),hashes.SHA1())).decode()
        self.assertIsNone(skin_property(ID, api, metadata))

    def test_game_output_redaction_across_chunks(self):
        class Stream:
            def __init__(self):self.chunks=iter([b'prefix top-',b'secret suffix top-secret\n',b''])
            def read1(self,size):return next(self.chunks)
            def close(self):pass
        with tempfile.TemporaryDirectory() as directory:
            process=SimpleNamespace(stdout=Stream());path=Path(directory)/'game.log'
            collect(process,path,['top-secret']);process.aetherloom_log_thread.join(3)
            self.assertEqual(path.read_bytes(),b'prefix [REDACTED] suffix [REDACTED]\n')


class OfflineSkinProfileTests(unittest.TestCase):
    def test_skin_issuer_serves_only_selected_offline_uuid(self):
        from urllib.request import urlopen
        import json
        from aetherloom.game_accounts import OfflineSkinProfile
        identity="12a8e0267dfe4fa89df54bc2e9cae1cb"
        profile=OfflineSkinProfile("OfflinePlayer",identity,"c2tpbg==.c2ln",{"skinDomains":["example.org"]})
        try:
            base=profile.issuer+"/sessionserver/session/minecraft/profile/"
            with urlopen(base+identity+"?unsigned=false",timeout=3) as response:
                value=json.load(response)
            self.assertEqual((value["id"],value["name"]),(identity,"OfflinePlayer"))
            self.assertEqual(value["properties"],[{"name":"textures","value":"c2tpbg==","signature":"c2ln"}])
            with urlopen(base+"a"*32,timeout=3) as response:
                self.assertEqual(response.status,204)
        finally:
            profile.close()
