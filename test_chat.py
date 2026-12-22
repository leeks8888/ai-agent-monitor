import json
from pathlib import Path
import tempfile
import unittest

import chat


class TranscriptTests(unittest.TestCase):
    def test_redaction(self):
        for value in ['api_key=DEMO', 'api key: DEMO', '--password DEMO',
                      'Authorization: Bearer DEMO', 'client_secret="DEMO VALUE"',
                      'https://name:DEMO@example.org', '비밀번호는 DEMO', '토큰: DEMO',
                      '-----BEGIN PRIVATE KEY-----\nDEMO\n-----END PRIVATE KEY-----',
                      'Cookie: first=value; second=DEMO','{"access_token":"DEMO"}']:
            self.assertNotIn('DEMO',chat.clean(value))

    def test_visible_fields(self):
        out=[]
        emit=lambda t,role,text:out.append((role,text))
        chat.project('ag',dict(type='PLANNER_RESPONSE',thinking='hidden',content='answer',
                     tool_calls=[dict(name='open',arguments='hidden')]),emit)
        chat.project('cc',dict(type='assistant',message=dict(content=[
            dict(type='thinking',thinking='hidden'),dict(type='text',text='visible')])),emit)
        chat.project('codex',dict(type='response_item',payload=dict(type='reasoning',text='hidden')),emit)
        self.assertEqual(out,[('assistant','answer'),('tool','open'),('assistant','visible')])

    def test_child_history_and_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'test.jsonl'
            def msg(text):
                return dict(type='response_item',payload=dict(type='message',role='user',content=text))
            meta=dict(type='session_meta',payload=dict(id='child',subagent_history_start_ordinal=2))
            path.write_text(''.join(json.dumps(r)+'\n' for r in [meta,msg('other'),msg('mine')]))
            ref=('codex',path,'child',root)
            d=chat.transcript(ref)
            self.assertEqual([r['text'] for r in d['rows']],['mine'])
            self.assertIsNone(chat.transcript(ref,d['revision']))
            with path.open('a') as f:f.write(json.dumps(msg('new'))+'\n')
            self.assertEqual(len(chat.transcript(ref,d['revision'])['rows']),2)
            self.assertRaises(ValueError,chat.transcript,('codex',path,'child',root/'other'))


if __name__=='__main__':unittest.main()
