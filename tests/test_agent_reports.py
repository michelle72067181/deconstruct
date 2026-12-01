"""User-facing source URL, traceable evidence, and saved-report reading checks.

No network or model generation: the fixed source/report below is a test fixture.
"""
import json
from pathlib import Path
import tempfile
import unittest

from processors.project_reports import Reports, normalize_url, validate_report


class AgentReportsTest(unittest.TestCase):
    def test_public_repository_homepages(self):
        for url in ('https://github.com/example/demo',
                    'https://github.com/example/demo.git/',
                    'https://deepwiki.com/example/demo'):
            with self.subTest(url=url):
                self.assertEqual(normalize_url(url), ('example', 'demo'))
        for url in ('https://github.com/example/demo/tree/main',
                    'https://other.example/example/demo',
                    'https://github.com/example/demo?token=secret'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                normalize_url(url)

    def test_report_citations_return_to_the_saved_source_lines(self):
        sha = 'a' * 40
        bundle = {'repo': 'example/demo', 'sha': sha, 'files': [
            {'path': 'main.py', 'lines': 3, 'text': 'def run():\n    return 1\nrun()'},
            {'path': 'README.md', 'lines': 2, 'text': '# Demo\nA small program.'},
        ]}
        base = f'https://github.com/example/demo/blob/{sha}/'
        report = ('# 示例报告\n\n## 模块\n' + '这是隔离测试用的可阅读示例正文。' * 50
                  + f'\n[入口]({base}main.py#L1-L3)\n## 阅读顺序\n'
                  + f'[说明]({base}README.md#L1-L2)\n## 范围\n未执行源码。')
        validate_report(report, bundle)
        for wrong in (report.replace('main.py#L1-L3', 'main.py#L1-L4'),
                      report.replace('main.py#L1-L3', 'unread.py#L1-L3'),
                      report.replace(sha, 'b' * 40)):
            with self.subTest(report=wrong[-100:]), self.assertRaises(ValueError):
                validate_report(wrong, bundle)

    def test_existing_report_is_readable_after_reopening(self):
        # Simulate the unchanged layout of an older migrated source report.
        with tempfile.TemporaryDirectory() as tmp:
            report_id = 'c' * 32
            folder = Path(tmp) / 'project-reports' / report_id
            folder.mkdir(parents=True)
            meta = {'id': report_id, 'repo': 'example/demo',
                    'url': 'https://github.com/example/demo', 'status': 'completed',
                    'message': '已生成', 'created_at': '2026-11-30T00:00:00+00:00',
                    'sha': 'a' * 40, 'scope': '隔离示例'}
            (folder / 'job.json').write_text(json.dumps(meta), encoding='utf-8')
            markdown = '# 已保存的源码报告\n\n旧内容保留。\n'
            (folder / 'report.md').write_text(markdown, encoding='utf-8')
            self.assertEqual(Reports(tmp).get(report_id)['markdown'], markdown)
            reopened = Reports(tmp)
            self.assertEqual(reopened.list()[0]['title'], 'example/demo')
            self.assertEqual(reopened.get(report_id)['markdown'], markdown)

    def test_first_saved_report_remains_discoverable_after_more_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            for number in range(31):
                report_id=f'{number:032x}'
                folder=Path(tmp)/'project-reports'/report_id
                folder.mkdir(parents=True)
                meta={'id':report_id,'repo':f'example/project-{number}','status':'completed',
                      'created_at':f'2026-11-30T00:{number:02d}:00+00:00','message':'已保存'}
                (folder/'job.json').write_text(json.dumps(meta),encoding='utf-8')
                (folder/'report.md').write_text('# 已保存报告\n原内容',encoding='utf-8')
            reopened=Reports(tmp)
            self.assertIn('0'*32,[item['id'] for item in reopened.list()])
            self.assertIn('原内容',reopened.get('0'*32)['markdown'])


if __name__ == '__main__':
    unittest.main()
