import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
from social import prepare as p, share as s

class Layout(unittest.TestCase):
    def test_example(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)/'montenegro'
            p.render(p.validate(p.EXAMPLE),folder)
            self.assertEqual(len(list(folder.glob('Instagram-*.jpg'))),3)
            self.assertTrue((folder/'LinkedIn.pdf').read_bytes().startswith(b'%PDF'))
            self.assertIn(p.EXAMPLE['url'],(folder/'linkedin.txt').read_text())
            self.assertNotIn('https://',(folder/'instagram.txt').read_text())

    def test_optional_chart(self):
        with tempfile.TemporaryDirectory() as root:
            d=p.EXAMPLE|{'big':'Trade','of':'','desk':'Global','source':'UN News',
                         'url':'https://news.un.org/en/story/2026/12/123'}
            p.render(p.validate(d),Path(root)/'world')
            with self.assertRaises(ValueError):
                p.render(p.validate(p.EXAMPLE|{'of':'2'}),Path(root)/'invalid')

    def test_no_custom_destinations(self):
        for bad in [{'url':'https://example.net/'},{'desk':'Markets'},{'headline':''}]:
            with self.assertRaises(ValueError):
                p.validate(p.EXAMPLE|bad)

    def test_new_only(self):
        a,b={'url':'a'}, {'url':'b'}
        with patch.object(p.subprocess,'check_output',side_effect=[
          json.dumps({'stories':[a,b]}),json.dumps({'stories':[{'url':'a/'}]})]):
            self.assertEqual(p.released('a'*40),[b])

    @patch.dict(os.environ,{},clear=True)
    def test_disabled(self):
        with self.assertRaises(SystemExit):
            s.main()

    @patch.dict(os.environ,{'IG_ACCESS_TOKEN':'test','IG_USER_ID':'123','LI_ACCESS_TOKEN':'test',
                             'LI_AUTHOR':'urn:li:organization:123'})
    def test_mock_delivery(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)
            (folder/'alt.json').write_text('["first","second","third"]')
            (folder/'instagram.txt').write_text('example')
            (folder/'linkedin.txt').write_text('example')
            (folder/'LinkedIn.pdf').write_bytes(b'PDF')
            with patch.object(s,'api',side_effect=[{'user_id':123}]+[{'id':i} for i in [1,2,3]]+
                [{'status_code':'FINISHED'}]*3+[{'id':4},{'status_code':'FINISHED'},{'id':5}]) as api:
                self.assertEqual(s.instagram(folder,['one','two','three']),5)
                self.assertIn(b'children=1%2C2%2C3',api.call_args_list[7].args[2])
            with patch.object(s,'api',side_effect=[
                 {'value':{'uploadUrl':'https://www.linkedin.com/dms-uploads/x','document':'urn:li:document:ABC'}},
                 {},{'status':'AVAILABLE'},{'id':'done'}]) as api:
                self.assertEqual(s.linkedin(folder,'Headline'),'done')
                self.assertEqual(api.call_args.args[2]['content']['media']['id'],'urn:li:document:ABC')
