import json
from pathlib import Path
import tempfile
import unittest
from aetherloom.store import Authority
from aetherloom.maintenance import collect,prune_orphan_versions,purge_expired_rooms


class StorageMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.now=1000
        self.store=Authority(Path(self.tmp.name),clock=lambda:self.now)
        self.room=self.store.create("owner")
        # These baseline cases exercise the single-head (minimal) policy.
        with self.store.connect() as c:
            c.execute("INSERT INTO retention VALUES (?,?)",(self.room,json.dumps(dict(count=1,days=0,mib=0))))
    def publish(self,room,data,parent=None):
        lease=self.store.claim(room,"owner")
        digest=self.store.put_blob(data)
        version=self.store.commit(room,"owner",lease["token"],lease["epoch"],parent,{"level.dat":{"size":len(data),"pieces":[[0,len(data),digest]]}})
        return version,digest
    def exists(self,digest):
        return (self.store.root/"blobs"/digest[:2]/digest).is_file()
    def test_incremental_old_blocks_reclaimed_after_grace(self):
        first,old=self.publish(self.room,b"old")
        second,new=self.publish(self.room,b"new",first)
        plan=collect(self.store,dry_run=True)
        self.assertEqual(plan["unreferenced_bytes"],3)
        collect(self.store);self.assertTrue(self.exists(old))
        self.now+=3601
        result=collect(self.store)
        self.assertEqual(result["bytes_freed"],3);self.assertFalse(self.exists(old));self.assertTrue(self.exists(new))
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT head FROM rooms WHERE id=?",(self.room,)).fetchone()["head"],second)
    def test_shared_blocks_and_deleted_rooms(self):
        first,shared=self.publish(self.room,b"same")
        other=self.store.create("owner");self.publish(other,b"same")
        self.publish(self.room,b"new",first)
        collect(self.store,grace=0);self.assertTrue(self.exists(shared))
        with self.store.connect() as c:c.execute("DELETE FROM rooms WHERE id=?",(other,))
        collect(self.store,grace=0);self.assertFalse(self.exists(shared))
    def test_preremove_holds_world_for_twelve_hours_then_reclaims_its_blocks(self):
        _,digest=self.publish(self.room,b"pending removal")
        deadline=self.now+12*60*60
        with self.store.connect() as c:c.execute("UPDATE rooms SET preremove_until=? WHERE id=?",(deadline,self.room))
        self.now=deadline-1
        self.assertEqual(purge_expired_rooms(self.store,now=self.now)["rooms"],0)
        self.assertTrue(self.exists(digest))
        self.now=deadline
        result=purge_expired_rooms(self.store,now=self.now)
        self.assertEqual(result["rooms"],1)
        self.assertEqual(result["bytes_freed"],len(b"pending removal"))
        self.assertFalse(self.exists(digest))
        with self.store.connect() as c:
            self.assertIsNone(c.execute("SELECT id FROM rooms WHERE id=?",(self.room,)).fetchone())
            self.assertEqual(c.execute("SELECT COUNT(*) FROM versions WHERE room=?",(self.room,)).fetchone()[0],0)
    def test_orphaned_legacy_room_versions_are_pruned_and_reclaimed(self):
        _,digest=self.publish(self.room,b"legacy orphan")
        with self.store.connect() as c:c.execute("DELETE FROM rooms WHERE id=?",(self.room,))
        result=prune_orphan_versions(self.store)
        self.assertEqual(result["rooms"],1)
        self.assertFalse(self.exists(digest))
    def test_active_host_and_recovery_upload_block_gc(self):
        digest=self.store.put_blob(b"orphan")
        lease=self.store.claim(self.room,"owner")
        self.assertTrue(collect(self.store,grace=0)["skipped"]);self.assertTrue(self.exists(digest))
        self.now+=61
        with self.store.connect() as c:c.execute("INSERT INTO recovery_uploads VALUES (?,?,?,?)",("ticket",self.room,"owner",self.now+60))
        self.assertTrue(collect(self.store,grace=0)["skipped"])
        self.now+=61
        self.assertEqual(collect(self.store,grace=0)["deleted"],1)
    def test_candidate_and_pre_restore_version_are_protected(self):
        old,old_digest=self.publish(self.room,b"before")
        digest=self.store.put_blob(b"candidate")
        candidate=self.store.candidate(self.room,"owner",old,{"level.dat":{"size":9,"pieces":[[0,9,digest]]}})
        collect(self.store,grace=0);self.assertTrue(self.exists(digest))
        restored=self.store.restore(self.room,"owner",candidate,old)
        self.publish(self.room,b"next",restored)
        collect(self.store,grace=0)
        self.assertTrue(self.exists(old_digest));self.assertFalse(self.exists(digest))
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT candidate FROM versions WHERE id=?",(candidate,)).fetchone()["candidate"],0)
    def test_missing_protected_data_aborts_before_any_deletion(self):
        _,digest=self.publish(self.room,b"current")
        orphan=self.store.put_blob(b"orphan")
        (self.store.root/"blobs"/digest[:2]/digest).unlink()
        with self.assertRaises(ValueError):collect(self.store,grace=0)
        self.assertTrue(self.exists(orphan))
    def test_referenced_again_during_grace_is_kept(self):
        orphan=self.store.put_blob(b"again");collect(self.store)
        self.publish(self.room,b"again");self.now+=3601
        collect(self.store);self.assertTrue(self.exists(orphan))
    def test_late_host_can_submit_candidate_using_archived_parent_id(self):
        old,_=self.publish(self.room,b"old")
        self.publish(self.room,b"current",old);collect(self.store,grace=0)
        digest=self.store.put_blob(b"recovered")
        candidate=self.store.candidate(self.room,"owner",old,{"level.dat":{"size":9,"pieces":[[0,9,digest]]}})
        self.assertTrue(candidate)
    def test_hash_verification_fails_closed_on_same_size_corruption(self):
        _,digest=self.publish(self.room,b"current")
        orphan=self.store.put_blob(b"orphan")
        (self.store.root/"blobs"/digest[:2]/digest).write_bytes(b"corrupt")
        with self.assertRaises(ValueError):collect(self.store,grace=0,verify=True)
        self.assertTrue(self.exists(orphan))
