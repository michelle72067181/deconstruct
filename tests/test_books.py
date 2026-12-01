"""真实PDF提取/存储与引用检查；模型替身只验证报告流程。"""
import tempfile
import io
import json
import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pymupdf

from processors.books import BookReports


def pdf_bytes(texts):
    with pymupdf.open() as doc:
        for text in texts:
            page = doc.new_page()
            page.insert_text((72, 72), text)
        return doc.tobytes()


def sample_result():
    return dict(summary="A rescue story", genre="Adventure",
                plot=[dict(name="Rescue", detail="Mira rescues Jon.", page=2, quote="Mira rescues Jon."),
                      dict(name="Wrong page", detail="Must not verify.", page=1, quote="Mira rescues Jon."),
                      dict(name="Invented", detail="Must not verify.", page=2, quote="Flying dragon")],
                relations=[], characters=[], world=[], gaps=["Only two pages supplied."],
                cast=[dict(name="Mira",category="Rescuer"),dict(name="Jon",category="Villager")],
                scenes=[dict(page=2,quote="Mira rescues Jon.",people=["Mira","Jon"]),
                        dict(page=2,quote="Mira rescues Jon.",people=["Mira","Jon"]),
                        dict(page=1,quote="Mira rescues Jon.",people=["Mira","Jon"])])


def wait_report(manager, report_id):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        report = manager.get(report_id)
        if report["status"] in ("completed", "failed", "paused"):
            return report
        time.sleep(.02)
    raise AssertionError("报告处理超时")


class BooksTests(unittest.TestCase):
    def test_chapter_notes_survive_failure_and_resume_with_recorded_usage(self):
        calls = []

        def generate(prompt, schema, *, usage):
            number = next(number for number in range(1, 7) if f'第{number}章' in prompt)
            calls.append(number)
            if calls == [1, 2]:
                raise ValueError('Codex 未完成测试中的第二章。')
            usage(dict(input_tokens=30, cached_input_tokens=5, output_tokens=10))
            return dict(summary=f'笔记 {number}', events=[], changes=[])

        source = '\n\n'.join(f'第{number}章 回目\n正文 {number}。' for number in range(1, 7)).encode()
        with tempfile.TemporaryDirectory() as folder, patch('processors.books.engine.generate', side_effect=generate):
            manager = BookReports(folder)
            report_id = manager.start(source, 'story.txt')['id']
            failed = wait_report(manager, report_id)
            self.assertEqual(failed['status'], 'failed')
            self.assertEqual([chapter['number'] for chapter in failed['chapter_notes']], [1])
            self.assertIn('笔记 1', failed['markdown'])
            self.assertEqual(failed['usage'], dict(attempts=2, reported=1, input_tokens=30, output_tokens=10))
            reopened = BookReports(folder)
            reopened.continue_chapters(report_id)
            paused = wait_report(reopened, report_id)
            self.assertEqual(paused['status'], 'paused')
            self.assertEqual([chapter['number'] for chapter in paused['chapter_notes']], [1, 2, 3, 4])
            self.assertEqual(calls, [1, 2, 2, 3, 4])
            self.assertEqual(paused['usage'], dict(attempts=5, reported=4, input_tokens=120, output_tokens=40))

    def test_chapter_budget_pauses_before_next_model_call(self):
        def generate(prompt, schema, *, usage):
            usage(dict(input_tokens=59_999, output_tokens=2))
            return dict(summary='已保存一回', events=[], changes=[])

        with tempfile.TemporaryDirectory() as folder, patch('processors.books.engine.generate', side_effect=generate) as model:
            manager = BookReports(folder)
            report_id = manager.start('第一回\n正文\n第二回\n正文'.encode(), 'story.txt')['id']
            report = wait_report(manager, report_id)
            self.assertEqual(report['status'], 'paused')
            self.assertIn('60,001 token', report['message'])
            self.assertEqual(len(report['chapter_notes']), 1)
            model.assert_called_once()

    def test_real_pdf_quotes_and_persistent_reopen_with_model_stub(self):
        with tempfile.TemporaryDirectory() as folder, patch("processors.books.engine.generate", return_value=sample_result()):
            manager = BookReports(folder)
            meta = manager.start(pdf_bytes(["Jon is trapped.", "Mira rescues Jon."]), "story.pdf")
            report = wait_report(manager, meta["id"])
            self.assertEqual(report["status"], "completed", report["message"])
            self.assertEqual(report["pages"], ["Jon is trapped.", "Mira rescues Jon."])
            self.assertEqual([x["verified"] for x in report["result"]["plot"]], [True, False, False])
            self.assertIn("PDF 第 2 页", report["markdown"])
            graph = report["result"]["graph"]
            self.assertEqual([node["name"] for node in graph["nodes"]], ["Jon", "Mira"])
            self.assertEqual(graph["edges"], [dict(source="Jon",target="Mira",count=1)])
            reopened = BookReports(folder)
            self.assertEqual(reopened.get(meta["id"]), report)
            self.assertEqual(reopened.list()[0]["id"], meta["id"])

    def test_scanned_pdf_reports_ocr_gap_without_model(self):
        with tempfile.TemporaryDirectory() as folder, patch("processors.books.engine.generate") as model:
            manager = BookReports(folder)
            meta = manager.start(pdf_bytes([""]), "scan.pdf")
            report = wait_report(manager, meta["id"])
            self.assertEqual(report["status"], "failed")
            self.assertIn("OCR", report["message"])
            model.assert_not_called()

    def test_restart_marks_unfinished_job_and_keeps_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder) / "book-reports" / ("a" * 32)
            job.mkdir(parents=True)
            (job / "meta.json").write_text(json.dumps(dict(id="a" * 32, title="saved", status="generating", message="处理中", created_at="2026-11-30T00:00:00+00:00")), encoding="utf-8")
            (job / "pages.json").write_text('["saved source text"]', encoding="utf-8")
            report = BookReports(folder).get("a" * 32)
            self.assertEqual(report["status"], "interrupted")
            self.assertEqual(report["pages"], ["saved source text"])

    def test_custom_api_flow_blocks_concurrent_task_and_never_persists_key(self):
        """API替身仅检查自定义配置、单任务和持久化流程，不验证服务可用性。"""
        entered, release = Event(), Event()

        def response(*args, **kwargs):
            entered.set()
            release.wait(5)
            return io.StringIO(json.dumps({"choices": [{"message": {"content": json.dumps(sample_result())}}]}))

        with tempfile.TemporaryDirectory() as folder, patch("processors.books.urlopen", side_effect=response):
            manager = BookReports(folder)
            key = "FLOW_TEST_KEY_NEVER_PERSIST"
            try:
                meta = manager.start(pdf_bytes(["Jon is trapped.", "Mira rescues Jon."]), "custom.pdf",
                                     dict(provider="custom", endpoint="https://example.invalid/v1", model="flow-test", key=key))
                self.assertTrue(entered.wait(5))
                with self.assertRaisesRegex(ValueError, "正在处理"):
                    BookReports(folder).start(pdf_bytes(["Another story."]), "second.pdf")
            finally:
                release.set()
            report = wait_report(manager, meta["id"])
            self.assertEqual(report["status"], "completed", report["message"])
            for path in Path(folder).rglob("*"):
                if path.is_file():
                    self.assertNotIn(key, path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
