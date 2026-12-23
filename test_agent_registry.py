import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import agent_registry as registry


class RegistryTests(unittest.TestCase):
    def test_profiles(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            (home/'profiles/demo').mkdir(parents=True)
            (home/'profile.yaml').touch()
            (home/'profiles/demo/config.yaml').touch()
            self.assertEqual([a['name'] for a in registry.hermes_profiles(home)],['default','demo'])

    def test_workspace_and_ambiguous_names(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            project=base/'Documents/project folder'
            (base/'projects').mkdir()
            (base/'projects/test.json').write_text(json.dumps(
                {'projectResources':{'resources':[{'folderUri':project.as_uri()}]}}))
            for path in (base/'agents/test.md',base/'plugins/demo/agents/test/agent.md',
                         project/'.agents/agents/test.md'):
                path.parent.mkdir(parents=True)
                path.write_text('---\nname: test\ndescription: demo\n---\nprivate instructions')
            with patch.object(Path,"home",return_value=base):
                agents=list(registry.antigravity_agents(base))
            self.assertEqual(len(agents),3)
            nodes={i:dict(source='Antigravity',role='test',_workspaces=paths)
                   for i,paths in enumerate(([project],[]))}
            registry.bind_agents(agents,nodes)
            self.assertIn('.agents/agents/test.md',nodes[0]['definitionFile'])
            self.assertNotIn('definitionFile',nodes[1])
            self.assertNotIn('private instructions',json.dumps(agents))

    def test_document_boundary(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            docs=home/'Documents'
            good=docs/'demo'
            outside=home/'Downloads/private'
            for root in (good,outside):
                (root/'.agents/agents').mkdir(parents=True)
            (docs/'alias').symlink_to(outside,target_is_directory=True)
            with patch.object(Path,'home',return_value=home):
                self.assertTrue(registry.document_project(good))
                self.assertFalse(registry.document_project(docs/'alias'))
                with patch.object(Path,'lstat',side_effect=AssertionError('outside lookup')):
                    for root in (outside,home/'Desktop',docs/'../Downloads/private',home/'Documents-old'):
                        self.assertFalse(registry.document_project(root))
