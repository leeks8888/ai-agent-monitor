import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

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
            project=base/'project folder'
            (base/'projects').mkdir()
            (base/'projects/test.json').write_text(json.dumps(
                {'projectResources':{'resources':[{'folderUri':project.as_uri()}]}}))
            for path in (base/'agents/test.md',base/'plugins/demo/agents/test/agent.md',
                         project/'.agents/agents/test.md'):
                path.parent.mkdir(parents=True)
                path.write_text('---\nname: test\ndescription: demo\n---\nprivate instructions')
            agents=list(registry.antigravity_agents(base))
            self.assertEqual(len(agents),3)
            nodes={i:dict(source='Antigravity',role='test',_workspaces=paths)
                   for i,paths in enumerate(([project],[]))}
            registry.bind_agents(agents,nodes)
            self.assertIn('.agents/agents/test.md',nodes[0]['definitionFile'])
            self.assertNotIn('definitionFile',nodes[1])
            self.assertNotIn('private instructions',json.dumps(agents))
