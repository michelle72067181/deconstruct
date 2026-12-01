"""User-visible persistence and export; model generation is tested separately."""
import tempfile
import unittest
from pathlib import Path

from workspace import Workspace


class WorkspaceTests(unittest.TestCase):
    def test_saved_video_is_readable_and_exportable_after_reopening_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Workspace(Path(folder))
            key = first.video.open_sample()
            second = Workspace(Path(folder))
            rows = second.list()
            self.assertIn(key, [r['id'] for r in rows if r['kind'] == 'video'])
            doc = second.get('video', key)
            self.assertEqual(doc['status'], 'completed')
            self.assertIn('bilibili.com', doc['markdown'])
            self.assertIn('截止时间', doc['markdown'])


if __name__ == '__main__':
    unittest.main()
