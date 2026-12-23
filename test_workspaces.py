import datetime
import http.client
import threading
import monitor
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import workspaces as ws


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)/('x'*90)
        self.now = int(time.time())
        self.day = datetime.date.today().isoformat()
        self.snap = json.dumps(dict(at=self.now, errors=0, agents=[], nodes=[
            dict(source='Codex',kind='메인',state='running',id='abc',title='SECRET'),
            dict(source='Codex',kind='작업',state='running',id='child',parent='abc',
                 files=['SECRET'],log=[[1,'SECRET']])]))
        self.history = {'abc':{self.day:[[self.now,'SECRET']]}}
        self.manager = ws.Manager(lambda:(self.snap,self.history),self.root)

    def test_modes(self):
        with patch.object(ws,'Link'):
            self.manager.update(dict(action='save',host='user@host',name='studio'))
            key = self.manager.entries[0]['id']
            self.manager.update(dict(action='select',id=key))
            self.manager.update(dict(action='mode',mode='collector'))
            self.addCleanup(lambda:self.manager.feed and self.manager.feed.close())
            self.assertEqual(self.manager.data()['nodes'],[])
            self.assertEqual(self.manager.activity(self.day),{})
            self.assertTrue((self.root/ws.FEED).is_socket())
            self.manager.update(dict(action='mode',mode='both'))
            self.assertIn(key,self.manager.links)
            self.manager.update(dict(action='mode',mode='dashboard'))
            self.assertFalse((self.root/ws.FEED).exists())
            restored = ws.Manager(self.manager.read,self.root)
            self.assertEqual(restored.selection,key)
            restored.update(dict(action='delete',id=key))
            self.assertEqual(restored.selection,'local')

    def test_redaction_and_namespaces(self):
        packet = ws.export(self.snap,self.history)
        self.assertNotIn('SECRET',json.dumps(packet))
        frame = ws.unpack(packet,'other')
        link = SimpleNamespace(cfg={'id':'other'},last=self.now,status='online',frame=frame)
        self.manager.links['other']=link
        self.assertEqual(self.manager.data()['nodes'][-1]['parent'],'other:abc')
        rows = self.manager.activity(self.day)
        self.assertEqual(rows['other:abc'],[(self.now,'원격 활동')])
        self.assertIn('abc',rows)
        with monitor.ThreadingHTTPServer(('127.0.0.1',0), monitor.Handler) as server:
            port = server.server_port
            with patch.object(monitor,'manager',self.manager), patch.object(monitor,'PORT',port):
                thread = threading.Thread(target=server.handle_request,daemon=True)
                thread.start()
                conn = http.client.HTTPConnection('127.0.0.1',port,timeout=3)
                try:
                    conn.request('GET','/activity?day='+self.day)
                    events = json.load(conn.getresponse())
                    self.assertEqual(events['other:abc'][0][0],self.now)
                finally:
                    conn.close()
                    thread.join(2)
        link.status = 'offline'
        self.assertEqual(self.manager.data()['nodes'][-1]['state'],'offline')
        self.assertEqual(self.manager.data()['nodes'][0]['state'],'running')

    def test_destinations(self):
        for host in ('-p22','foo;date','foo bar','a@-b','a\nb'):
            with self.assertRaises(ValueError):
                ws.settings(dict(host=host,name='test'))
        self.assertIn('-oStrictHostKeyChecking=yes',ws.command(ws.settings(dict(host='home',name='home'))))
