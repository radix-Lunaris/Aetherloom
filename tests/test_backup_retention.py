from pathlib import Path
import importlib.util
import io
import os
import tarfile
import tempfile
import unittest
spec=importlib.util.spec_from_file_location("prune_backups",Path(__file__).resolve().parents[1]/"scripts"/"prune_backups.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class BackupRetentionTests(unittest.TestCase):
    def backup(self,root,name,timestamp):
        folder=root/name;folder.mkdir()
        for name in ("world-data.tgz","source-config.tgz"):
            with tarfile.open(folder/name,"w:gz") as archive:
                info=tarfile.TarInfo("fixture");info.size=4;archive.addfile(info,io.BytesIO(b"data"))
        for name,data in (("aetherloom.sql","SQL"),("metadata-before.sha256","same"),("metadata-after.sha256","same")):
            (folder/name).write_text(data)
        os.utime(folder/"metadata-after.sha256",(timestamp,timestamp))
        return folder
    def test_keeps_two_complete_backups_and_ignores_incomplete(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            old=self.backup(root,"old",1000);self.backup(root,"middle",2000);self.backup(root,"latest",3000)
            incomplete=root/"running";incomplete.mkdir();(incomplete/"partial").write_text("keep")
            self.assertTrue(module.prune(root)["planned"])
            self.assertTrue(old.exists())
            result=module.prune(root,apply=True)
            self.assertEqual(result["removed"],["old"]);self.assertTrue(incomplete.exists());self.assertFalse(old.exists())
    def test_corrupt_latest_backup_prevents_deleting_old(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            old=self.backup(root,"old",1000);self.backup(root,"middle",2000);latest=self.backup(root,"latest",3000)
            (latest/"world-data.tgz").write_bytes(b"corrupt")
            with self.assertRaises(Exception):module.prune(root,apply=True)
            self.assertTrue(old.exists())
