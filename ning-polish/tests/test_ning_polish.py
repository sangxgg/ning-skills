import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_rules', ROOT / 'scripts/check_rules.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class NingPolishTests(unittest.TestCase):
    def test_preserved_title_and_quote(self):
        original = '# 测试\n\n请进行资料的整理。\n\n> 您好，保留这句。\n'
        polished = '# 测试-润色版-v1\n\n# 测试\n\n请整理资料。\n\n> 您好，保留这句。\n'
        result = checker.analyze(polished, original)
        self.assertEqual(result['hard'], [])
        self.assertEqual(result['info']['原文段落数'], result['info']['润色后段落数'])

    def test_changed_quote_is_hard_error(self):
        result = checker.analyze('# 标题-润色版-v1\n\n# 标题\n\n> 已修改\n', '# 标题\n\n> 原文\n')
        self.assertTrue(any('引用块' in h for h in result['hard']))

    def test_long_sentence_and_original_entity_are_hints(self):
        body = '这是一段原文内容' * 7 + '，原有实体 &#x5199;。'
        result = checker.analyze('# 标题-润色版-v1\n\n# 标题\n\n' + body, '# 标题\n\n' + body)
        self.assertEqual(result['hard'], [])
        self.assertTrue(any('HTML 实体' in h for h in result['soft']))
        self.assertTrue(any('超过 45 字' in h for h in result['soft']))

    def test_missing_index_row_is_rejected(self):
        marked = '# 标题-审校版-v1\n\n## 全文（修订标记）\n\n〔01〕~~旧~~**新**。\n\n## 改动索引\n\n| 编号 | 位置 |\n| --- | --- |\n'
        result = checker.analyze(marked)
        self.assertTrue(any('索引表' in h for h in result['hard']))

    def test_formal_address_and_technical_terms_are_preserved(self):
        original = '# 技术分享\n\n您可以使用 API 访问模型。\n'
        polished = '# 技术分享-润色版-v1\n\n# 技术分享\n\n您可以使用 API 访问模型。\n'
        result = checker.analyze(polished, original)
        self.assertEqual(result['hard'], [])
        self.assertFalse(any('须改为「你」' in item for item in result['soft']))

    def test_dash_is_a_review_hint_not_a_hard_error(self):
        original = '# 标题\n\n这个结果——还需要验证。\n'
        polished = '# 标题-润色版-v1\n\n# 标题\n\n这个结果——还需要验证。\n'
        result = checker.analyze(polished, original)
        self.assertEqual(result['hard'], [])
        self.assertTrue(any('破折号' in item for item in result['soft']))

    def test_explicit_paragraph_changes_are_not_hard_errors(self):
        original = '# 标题\n\n第一句。第二句。\n'
        polished = '# 标题-润色版-v1\n\n# 标题\n\n第一句。\n\n第二句。\n'
        default = checker.analyze(polished, original)
        allowed = checker.analyze(polished, original, allow_paragraph_changes=True)
        self.assertTrue(any('段落数' in item for item in default['hard']))
        self.assertFalse(any('段落数' in item for item in allowed['hard']))
        self.assertTrue(any('段落数' in item for item in allowed['soft']))

    def test_explicit_title_changes_are_not_hard_errors(self):
        original = '# 原标题\n\n正文内容。\n'
        polished = '# 新标题-润色版-v1\n\n# 新标题\n\n正文内容。\n'
        default = checker.analyze(polished, original)
        allowed = checker.analyze(polished, original, allow_title_changes=True)
        self.assertTrue(any('标题' in item for item in default['hard']))
        self.assertFalse(any('标题' in item for item in allowed['hard']))
        self.assertTrue(any('标题' in item for item in allowed['soft']))

    def test_marked_output_and_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            original, polished, output = d/'原文.md', d/'润色.md', d/'审校.md'
            original.write_text('# 测试\n\n请进行资料的整理。\n\n> 原始提示词\n', encoding='utf-8')
            polished.write_text('# 测试-润色版-v1\n\n# 测试\n\n请整理资料。\n\n> 原始提示词\n', encoding='utf-8')
            cmd = [sys.executable, str(ROOT/'scripts/make_marked.py'), str(original), str(polished), '-o', str(output)]
            first = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertIn('# 测试\n', output.read_text(encoding='utf-8'))
            result = checker.analyze(output.read_text(encoding='utf-8'), original.read_text(encoding='utf-8'))
            self.assertEqual(result['hard'], [])
            before = output.read_text(encoding='utf-8')
            again = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(output.read_text(encoding='utf-8'), before)
            polished.write_text('# 测试-润色版-v1\n\n# 测试\n\n请整理资料。\n\n> 被修改的提示词\n', encoding='utf-8')
            bad = subprocess.run(cmd[:-1] + [str(d/'另一个.md')], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn('引用块', bad.stderr)
            self.assertFalse((d/'另一个.md').exists())


if __name__ == '__main__':
    unittest.main()
