"""Synthetic regressions for local settings and mixed printed / handwritten baselines."""
from unittest import TestCase,main
from unittest.mock import patch,MagicMock
from pathlib import Path
import os,sys,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import mysql_local as mysql
from recognize import recover_signing_lines
import numpy as np

class Portable(TestCase):
    def test_external_mysql(self):
        with tempfile.TemporaryDirectory() as td, patch.object(mysql,'config_file',return_value=Path(td)/'settings.json'),patch.object(mysql,'home',return_value=Path(td)),patch.object(mysql,'client') as client,patch.object(mysql.credentials,'store',return_value='ref-1'),patch.object(mysql.credentials,'retrieve',return_value='secret-string'):
            self.assertEqual(mysql.autostatus(),'')
            client.assert_not_called()
            cur=client.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            cur.fetchone.return_value=('db_test','9.7')
            settings=dict(user='tester',password='secret-string',database='db_test')
            mysql.configure(settings)
            saved=mysql.config_file().read_bytes()
            self.assertNotIn(b'secret-string',saved)
            self.assertEqual(json.loads(saved)['port'],3306)
            cur.fetchone.return_value=('9.7','db_test','utf8mb4')
            self.assertIn('db_test',mysql.autostatus())
            self.assertEqual(client.call_count,2)
            self.assertTrue(all(t.args[0].startswith('SELECT') for t in cur.execute.call_args_list))
            client.side_effect=OSError('offline')
            with self.assertRaises(OSError):mysql.configure(settings)
            self.assertEqual(saved,mysql.config_file().read_bytes())

    def test_signature_line(self):
        m=MagicMock()
        m.predict.return_value=('Done in duplicate in Lisbon on 28 April 2017',.91)
        b=dict(t='Done ine',x=60,y=35,w=520,h=62,c=.55)
        marks=set()
        recover_signing_lines([b],np.full((900,700),255,np.uint8),m,[],marks)
        self.assertIn('Lisbon',b['t'])
        self.assertEqual(b['alternative'],'Done ine')
        self.assertIn('field',marks)

    def test_seal(self):
        model=MagicMock()
        img=np.full((900,600),255,np.uint8)
        box=dict(t='于上海',x=350,y=360,w=94,h=22,c=.98)
        model.predict.return_value=('二〇二五年二月三十日于上海',.96)
        marks=set()
        recover_signing_lines([box],img,model,[(300,286,96)],marks)
        self.assertEqual('于上海',box['t'])
        model.predict.return_value=('二〇二五年二月二十日于上海',.96)
        recover_signing_lines([box],img,model,[(300,286,96)],marks)
        self.assertIn('二月二十日',box['t'])
        self.assertIn('field',marks)

if __name__=='__main__':main()
