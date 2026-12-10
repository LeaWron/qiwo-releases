#!/usr/bin/env python3
"""Isolated end-to-end installer tests. No system install, network or sudo needed.

The real installer CLI/control flow runs with OS install/build boundaries stubbed.
Only temporary script copies receive the small fixture's expected SHA-256; shipped
installers always retain the authoritative 366 MiB model hash.
"""
import hashlib
import http.server
import json
import os
from pathlib import Path
import pty
import re
import shutil
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / 'qiwo-releases/updates/grammar-models.json'
MODEL = json.loads(CATALOG.read_text())['models'][0]
GOOD = b'qiwo test grammar fixture\n' * 128
BAD = b'corrupt grammar\n'
FIXTURE_SHA = hashlib.sha256(GOOD).hexdigest()
OFFLINE = b'grammar:\n  language: zh-moqi\n  non_collocation_penalty: -4\n'


def executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


class Handler(http.server.BaseHTTPRequestHandler):
    payload = GOOD
    requests = []

    def do_GET(self):
        self.requests.append(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.payload)

    def log_message(self, *_args):
        pass


class Installers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.mirror = f'http://127.0.0.1:{cls.server.server_port}/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def run_install(self, platform, options=(), env_extra=None, tty_answer=None,
                    preserve_model=False):
        with tempfile.TemporaryDirectory(prefix='qiwo-grammar-test-') as folder:
            tmp = Path(folder)
            tools = tmp / 'bin'
            tools.mkdir()
            work = tmp / 'tmp'
            work.mkdir()
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith('QIWO_') and not k.lower().endswith('proxy')}
            env.update(PATH=str(tools) + os.pathsep + os.environ['PATH'], TMPDIR=str(work),
                       NO_PROXY='127.0.0.1,localhost')
            env.update(env_extra or {})
            local = tmp / 'local.gram'
            local.write_bytes(GOOD)
            corrupt = tmp / 'corrupt.gram'
            corrupt.write_bytes(BAD)
            args = [str(x).replace('{good}', str(local)).replace('{bad}', str(corrupt))
                    for x in options]
            env = {k: v.replace('{good}', str(local)) for k, v in env.items()}
            if platform == 'linux':
                tree = tmp / 'linux'
                tree.mkdir()
                script = tree / 'install-linux.sh'
                text = (ROOT / 'qiwo-ibus/install-linux.sh').read_text()
                executable(tree / 'scripts/setup-linux-deps.sh', '#!/bin/bash\nexit 0\n')
                executable(tools / 'uname', '#!/bin/bash\necho Linux\n')
                if not shutil.which('sha256sum'):
                    executable(tools / 'sha256sum', '#!/usr/bin/env python3\nimport sys,hashlib\nprint(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest()+"  "+sys.argv[1])\n')
                (tree / 'qiwo-rime-data').mkdir()
                (tree / 'qiwo-rime-data/rime_frost.schema.yaml').write_text('schema: {}\n')
                sync = tmp / 'sync'
                executable(sync, '#!/bin/bash\necho init-frost sync-user-dict\n')
                executable(tools / 'cmake', '''#!/usr/bin/env python3
import json,sys,pathlib,os
args=sys.argv[1:]
if '-S' in args:
 b=pathlib.Path(args[args.index('-B')+1]);b.mkdir(parents=True,exist_ok=True)
 data={a.split('=',1)[0]:a.split('=',1)[1] for a in args if a.startswith('-D')}
 (b/'stub.json').write_text(json.dumps(data))
elif '--target' in args:
 b=pathlib.Path(args[args.index('--build')+1]);d=json.loads((b/'stub.json').read_text());p=pathlib.Path(d['-DCMAKE_INSTALL_PREFIX']);r=pathlib.Path(d['-DQIWO_RIME_DATA_DIR'])
 for name in ['share/ibus/component/qiwo.xml','share/applications/qiwo-webdav-settings.desktop']:
  f=p/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('stub')
 for name in ['lib/qiwo/ibus-engine-qiwo','bin/qiwo-webdav-settings','share/qiwo/qiwo-rime-sync']:
  f=p/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('#!/bin/bash\\necho init-frost sync-user-dict\\n');f.chmod(0o755)
 for name,text in {'rime_frost.schema.yaml':'schema: {}','default.yaml':'auto_commit_spacing','lua/corrector.lua':'-- stub','qiwo_grammar.yaml':'grammar:\\n  language: zh-moqi\\n  non_collocation_penalty: -4\\n'}.items():
  f=r/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text)
''')
                target = tmp / 'prefix/share/qiwo/rime-data'
                if preserve_model:
                    target.mkdir(parents=True)
                    (target / MODEL['filename']).write_bytes(b'previous-model')
                base_args = ['--prefix', str(tmp / 'prefix'), '--sync-bin', str(sync),
                             '--skip-setup', '--skip-ibus-restart']
            else:
                tree = tmp / 'archive'
                tree.mkdir()
                # Exercise the actual archive generator used by all three CI workflows.
                subprocess.run(['bash', str(ROOT / 'qiwo-mac/package/make_archive'),
                                '--installer-dir', str(tree)], check=True)
                script = tree / 'install.sh'
                text = script.read_text()
                for command in ['sudo', 'killall', 'mdimport', 'xattr', 'dscl', 'stat', 'ditto']:
                    text = text.replace('/usr/bin/' + command, str(tools / command))
                text = re.sub(r'LSREGISTER="[^"]+"', 'LSREGISTER="/nonexistent/lsregister"', text)
                executable(tools / 'sudo', '''#!/usr/bin/env python3
import os,sys
args=sys.argv[1:]
if args[:1]==['-u']:args=args[2:]
os.execvp(args[0],args)
''')
                for name in ['killall', 'mdimport', 'xattr']:
                    executable(tools / name, '#!/bin/bash\nexit 0\n')
                executable(tools / 'stat', '#!/bin/bash\nid -un\n')
                executable(tools / 'dscl', f'#!/bin/bash\necho "NFSHomeDirectory: {tmp}"\n')
                executable(tools / 'ditto', '#!/usr/bin/env python3\nimport shutil,sys\nshutil.copytree(sys.argv[1],sys.argv[2],dirs_exist_ok=True)\n')
                executable(tree / 'postinstall', '#!/bin/bash\necho Main-postinstall-PASS\n')
                app = tree / 'Qiwo.app'
                executable(app / 'Contents/MacOS/Qiwo', '#!/bin/bash\nexit 0\n')
                shared = app / 'Contents/SharedSupport'
                shared.mkdir(parents=True)
                (shared / 'qiwo_grammar.yaml').write_bytes(OFFLINE)
                if preserve_model:
                    (shared / MODEL['filename']).write_bytes(b'previous-model')
                target = tmp / 'installed/Qiwo.app/Contents/SharedSupport'
                base_args = ['--dstroot', str(tmp / 'installed'), '--keep-webdav-settings']
            # Fixture-only pin substitution; never modify authoritative repo constants.
            text = text.replace(MODEL['sha256'], FIXTURE_SHA)
            executable(script, text)
            subprocess.run(['bash', '-n', str(script)], check=True)
            count = len(Handler.requests)
            if tty_answer is None:
                proc = subprocess.run(['bash', str(script), *base_args, *args], input='',
                                      capture_output=True, text=True, env=env, timeout=30)
            else:
                master, slave = pty.openpty()
                os.write(master, tty_answer.encode())
                try:
                    proc = subprocess.run(['bash', str(script), *base_args, *args], stdin=slave,
                                          capture_output=True, text=True, env=env, timeout=30)
                finally:
                    os.close(master)
                    os.close(slave)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            if platform == 'mac':
                self.assertIn('Main-postinstall-PASS', proc.stdout)
            self.assertFalse(list(work.iterdir()), proc.stderr)
            self.assertFalse(list(target.glob('.qiwo-grammar.*')), proc.stderr)
            model_path = target / MODEL['filename']
            return {'config': (target / 'qiwo_grammar.yaml').read_bytes(),
                    'model': model_path.read_bytes() if model_path.exists() else None,
                    'requests': len(Handler.requests) - count,
                    'output': proc.stdout + proc.stderr}

    def test_install_matrix(self):
        for platform in ['linux', 'mac']:
            cases = [
                ('noninteractive-default', (), {}, False),
                ('explicit-skip', ('--without-grammar',), {'QIWO_INSTALL_GRAMMAR': '1'}, False),
                ('local-import', ('--grammar-file', '{good}'), {}, True),
                ('local-env', (), {'QIWO_GRAMMAR_FILE': '{good}'}, True),
                ('custom-local-bypass', ('--grammar-file', '{bad}', '--skip-grammar-sha256'), {}, True),
                ('local-sha-failure', ('--grammar-file', '{bad}'), {}, False),
                ('http-download', ('--with-grammar', '--grammar-mirror', self.mirror), {}, True),
                ('http-env', (), {'QIWO_INSTALL_GRAMMAR': '1', 'QIWO_GRAMMAR_MIRROR': self.mirror}, True),
                ('http-sha-failure', ('--with-grammar', '--grammar-mirror', self.mirror, '--skip-grammar-sha256'), {}, False),
                ('http-network-failure', ('--with-grammar', '--grammar-mirror', 'http://127.0.0.1:1/'), {}, False),
            ]
            for name, args, env, enabled in cases:
                with self.subTest(platform=platform, case=name):
                    Handler.payload = BAD if name == 'http-sha-failure' else GOOD
                    result = self.run_install(platform, args, env)
                    if enabled:
                        self.assertIn(b'language: wanxiang-lts-zh-hans', result['config'])
                        for key, value in MODEL['grammar_config'].items():
                            self.assertIn(f'{key}: {value}'.encode(), result['config'])
                        self.assertEqual(result['model'], BAD if 'bypass' in name else GOOD)
                    else:
                        self.assertEqual(result['config'], OFFLINE)
                        self.assertIsNone(result['model'])
                    if not name.startswith('http-'):
                        self.assertEqual(result['requests'], 0)
                    if 'sha-failure' in name:
                        self.assertIn('SHA-256 mismatch', result['output'])
                    print(platform, name, 'PASS')
            with self.subTest(platform=platform, case='preserve-previous-model'):
                result = self.run_install(platform, ('--grammar-file', '{bad}'), preserve_model=True)
                self.assertEqual(result['model'], b'previous-model')
                self.assertEqual(result['config'], OFFLINE)
                print(platform, 'preserve-previous-model PASS')
            with self.subTest(platform=platform, case='tty-default-no'):
                result = self.run_install(platform, tty_answer='\n')
                self.assertEqual(result['config'], OFFLINE)
                self.assertEqual(result['requests'], 0)
                self.assertIn('[y/N]', result['output'])
                print(platform, 'tty-default-no PASS')

    def test_catalog_and_generated(self):
        subprocess.run(['python3', str(ROOT / 'qiwo-releases/tools/sync_grammar_installers.py'),
                        '--check'], check=True)
        path = os.environ.get('QIWO_TEST_GRAM_FILE')
        if path:
            with Path(path).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), MODEL['sha256'])
            self.assertEqual(Path(path).stat().st_size, MODEL['size'])
            print('Authoritative local model size/SHA-256 PASS')

    def test_nsis_static(self):
        text = (ROOT / 'qiwo-win/output/install.nsi').read_text()
        self.assertEqual(len(re.findall(r'^Section(?:\s|$)', text, re.M)),
                         len(re.findall(r'^SectionEnd$', text, re.M)))
        self.assertEqual(len(re.findall(r'^Function\s', text, re.M)),
                         len(re.findall(r'^FunctionEnd$', text, re.M)))
        self.assertIn('!insertmacro MUI_PAGE_COMPONENTS', text)
        block = re.search(r'^Section /o "万象.*?^SectionEnd$', text, re.S | re.M).group()
        self.assertIn('install-grammar.ps1', block)
        self.assertNotRegex(block, r'(?m)^\s*(Abort|Quit|SetErrorLevel)\b')
        self.assertIn('ClearErrors', block)
        for region in re.findall(r'(?ms)^(?:Section\b|Function\b|!macro\b).*?^(?:SectionEnd|FunctionEnd|!macroend)\s*$', text):
            labels = set(re.findall(r'^\s*(\w+):', region, re.M))
            for operands in re.findall(r'^\s*IfErrors\s+([^;\n]+)', region, re.M):
                for token in operands.split():
                    self.assertTrue(token in labels or re.fullmatch(r'[+-]?\d+', token), token)
        stack = []
        for word in re.findall(r'\$\{(IfNot|If|ElseIf|Else|EndIf|Endif)\}', text):
            if word in ['If', 'IfNot']: stack.append(word)
            elif word in ['EndIf', 'Endif']:
                self.assertTrue(stack)
                stack.pop()
            else: self.assertTrue(stack)
        self.assertFalse(stack)
        helper = (ROOT / 'qiwo-win/output/install-grammar.ps1').read_text()
        self.assertIn('Get-FileHash -LiteralPath $incoming -Algorithm SHA256', helper)
        self.assertLess(helper.index('if ($actual -ine $ExpectedSha256)'),
                        helper.index('[IO.File]::Replace($incoming'))
        self.assertIn('GetSystemWebProxy', helper)
        self.assertIn('QIWO_GRAMMAR_MIRROR', helper)
        self.assertIn('finally {', helper)
        print('NSIS sections/functions/LogicLib/IfErrors/optional failure path PASS')
        print('makensis:', shutil.which('makensis') or 'not installed (static validation only)')


if __name__ == '__main__':
    unittest.main(verbosity=2)
