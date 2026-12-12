#!/usr/bin/env python3
"""Isolated end-to-end installer tests. No system install, network or sudo needed.

The real installer CLI/control flow runs with OS install/build boundaries stubbed.
Only temporary script copies receive the small fixture's size and SHA-256; shipped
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
import textwrap
import threading
import unittest

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / 'qiwo-releases/updates/grammar-models.json'
MODEL = json.loads(CATALOG.read_text())['models'][0]
GOOD = b'qiwo test grammar fixture\n' * 128
BAD = b'corrupt grammar\n'
WRONG_HASH = b'!' * len(GOOD)
ACTIVE = b'grammar:\n  language: wanxiang-lts-zh-hans\n  collocation_penalty: -17\n'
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
                    installed=None, config=None, bundle=None, bundle_config=ACTIVE):
        with tempfile.TemporaryDirectory(prefix='qiwo-grammar-test-') as folder:
            tmp = Path(folder)
            tools = tmp / 'bin'
            tools.mkdir()
            work = tmp / 'tmp'
            work.mkdir()
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith('QIWO_') and not k.lower().endswith('proxy')}
            env.update(HOME=str(tmp), PATH=str(tools) + os.pathsep + os.environ['PATH'], TMPDIR=str(work),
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
                (tree / 'qiwo-input-format-core').mkdir()
                (tree / 'qiwo-input-format-core/Cargo.toml').touch()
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
                shared_target = tmp / 'installed/Qiwo.app/Contents/SharedSupport'
                if bundle is not None:
                    shared_target.mkdir(parents=True)
                    (shared_target / MODEL['filename']).write_bytes(bundle)
                    (shared_target / 'qiwo_grammar.yaml').write_bytes(bundle_config)
                target = tmp / 'Library/Rime'
                base_args = ['--dstroot', str(tmp / 'installed'), '--keep-webdav-settings']
            model_path = target / MODEL['filename']
            if installed is not None or config is not None:
                target.mkdir(parents=True)
            if installed is not None:
                model_path.write_bytes(installed)
                original = model_path.stat().st_ino
            if config is not None:
                (target / 'qiwo_grammar.yaml').write_bytes(config)
            # Fixture-only pin substitution; never modify authoritative repo constants.
            text = text.replace(MODEL['sha256'], FIXTURE_SHA)
            text = text.replace(f"QIWO_MODEL_SIZE={MODEL['size']}", f"QIWO_MODEL_SIZE={len(GOOD)}")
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
            config_path = target / 'qiwo_grammar.yaml'
            if platform == 'mac':
                self.assertEqual((shared_target / 'qiwo_grammar.yaml').read_bytes(), OFFLINE)
                if not config_path.exists():
                    config_path = shared_target / 'qiwo_grammar.yaml'
            return {'config': config_path.read_bytes(),
                    'same_file': installed is not None and model_path.exists() and model_path.stat().st_ino == original,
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
                result = self.run_install(platform, ('--grammar-file', '{bad}'), installed=b'previous-model')
                self.assertEqual(result['model'], b'previous-model')
                self.assertEqual(result['config'], OFFLINE)
                print(platform, 'preserve-previous-model PASS')
            with self.subTest(platform=platform, case='tty-default-no'):
                result = self.run_install(platform, tty_answer='\n')
                self.assertEqual(result['config'], OFFLINE)
                self.assertEqual(result['requests'], 0)
                self.assertIn('[y/N]', result['output'])
                print(platform, 'tty-default-no PASS')

    def test_upgrade(self):
        Handler.payload = GOOD
        opt_in = ('--with-grammar', '--grammar-mirror', self.mirror)
        for platform in ('linux', 'mac'):
            for old in (GOOD, WRONG_HASH, BAD):
                with self.subTest(platform=platform, size=len(old), valid=old == GOOD):
                    result = self.run_install(platform, opt_in, installed=old, config=OFFLINE)
                    self.assertEqual(result['requests'], 0 if old == GOOD else 1)
                    self.assertEqual(result['model'], GOOD)
                    self.assertIn(b'language: wanxiang-lts-zh-hans', result['config'])
                    if old == GOOD:
                        self.assertTrue(result['same_file'])
                        self.assertIn('skipping download', result['output'])
            for args in ((), ('--without-grammar',), opt_in):
                with self.subTest(platform=platform, options=args):
                    result = self.run_install(platform, args, installed=GOOD, config=ACTIVE)
                    self.assertEqual(result['requests'], 0)
                    self.assertTrue(result['same_file'])
                    self.assertEqual(result['config'], ACTIVE)
            result = self.run_install(platform, installed=GOOD, config=OFFLINE)
            self.assertEqual(result['config'], OFFLINE)
            self.assertEqual(result['requests'], 0)

    def test_old_mac_bundle(self):
        Handler.payload = GOOD
        opt_in = ('--with-grammar', '--grammar-mirror', self.mirror)
        for args in ((), ('--without-grammar',), opt_in):
            result = self.run_install('mac', args, bundle=GOOD)
            self.assertEqual(result['requests'], 0)
            self.assertEqual(result['config'], ACTIVE)
            self.assertEqual(result['model'], GOOD)
        result = self.run_install('mac', bundle=GOOD, installed=GOOD, config=OFFLINE)
        self.assertTrue(result['same_file'])
        self.assertEqual(result['config'], OFFLINE)
        result = self.run_install('mac', opt_in, bundle=GOOD, installed=WRONG_HASH)
        self.assertEqual(result['requests'], 0)
        self.assertEqual(result['model'], GOOD)
        result = self.run_install('mac', opt_in, bundle=WRONG_HASH)
        self.assertEqual(result['requests'], 1)
        self.assertEqual(result['model'], GOOD)

    def test_catalog_and_generated(self):
        subprocess.run(['python3', str(ROOT / 'qiwo-releases/tools/sync_grammar_installers.py'),
                        '--check'], check=True)
        path = os.environ.get('QIWO_TEST_GRAM_FILE')
        if path:
            with Path(path).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), MODEL['sha256'])
            self.assertEqual(Path(path).stat().st_size, MODEL['size'])
            print('Authoritative local model size/SHA-256 PASS')

    def test_ibus_binary_packages(self):
        # Reproduce the workflow's script assembly, with /usr and OS operations
        # redirected into the sandbox. Never invoke real sudo, IBus or ldconfig.
        repo = ROOT / 'qiwo-ibus'
        for workflow in ('commit-ci', 'pull-request-ci', 'release-ci'):
            with self.subTest(workflow=workflow), tempfile.TemporaryDirectory() as folder:
                pkg = Path(folder)
                tools = pkg / 'bin'
                tools.mkdir()
                executable(tools / 'sudo', '#!/bin/bash\nexec "$@"\n')
                for name in ('ibus-daemon', 'ldconfig'):
                    executable(tools / name, '#!/bin/bash\nexit 0\n')
                executable(tools / 'cp', """#!/bin/bash
if [[ $1 == -a && $2 == --remove-destination ]]; then
  shift 2
  exec /bin/cp -R "$1" "$2"
fi
exec /bin/cp "$@"
""")
                if not shutil.which('sha256sum'):
                    executable(tools / 'sha256sum', '#!/bin/bash\nexec shasum -a 256 "$@"\n')
                env = {k: v for k, v in os.environ.items() if not k.startswith('QIWO_')}
                prefix = pkg / 'prefix'
                env.update(PATH=str(tools) + os.pathsep + os.environ['PATH'],
                           PKG_DIR=str(pkg), PREFIX=str(prefix), QIWO_GRAMMAR_MIRROR=self.mirror)
                yml = (repo / '.github/workflows' / (workflow + '.yml')).read_text()
                start = yml.index("          sed -n '1,/^# END QIWO BINARY INSTALLER")
                end = yml.index('          chmod +x ${PKG_DIR}/install.sh', start)
                subprocess.run(['bash', '-ec', textwrap.dedent(yml[start:end])], cwd=repo,
                               env=env, check=True)
                script = pkg / 'install.sh'
                text = script.read_text().replace('!= /usr', '!= "$PREFIX"')
                text = text.replace(MODEL['sha256'], FIXTURE_SHA)
                text = text.replace(f"QIWO_MODEL_SIZE={MODEL['size']}", f"QIWO_MODEL_SIZE={len(GOOD)}")
                script.write_text(text)
                subprocess.run(['bash', '-n', str(script)], check=True)
                src = pkg / 'usr/share/qiwo/rime-data'
                src.mkdir(parents=True)
                (src / 'qiwo_grammar.yaml').write_bytes(OFFLINE)
                target = prefix / 'share/qiwo/rime-data'
                target.mkdir(parents=True)
                (target / MODEL['filename']).write_bytes(GOOD)
                config = target / 'qiwo_grammar.yaml'
                count = len(Handler.requests)
                for args, before in [((), ACTIVE), (('--with-grammar',), OFFLINE)]:
                    config.write_bytes(before)
                    proc = subprocess.run(['bash', str(script), *args], env=env, capture_output=True,
                                          text=True, timeout=30)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertEqual(len(Handler.requests), count)
                    self.assertIn(b'language: wanxiang-lts-zh-hans', config.read_bytes())
                    if not args:
                        self.assertEqual(config.read_bytes(), ACTIVE)

    @unittest.skipUnless(shutil.which('pwsh'), 'requires PowerShell')
    def test_powershell_upgrade(self):
        output = ROOT / 'qiwo-win/output'
        for old, response in [(GOOD, GOOD), (WRONG_HASH, GOOD), (BAD, GOOD), (None, GOOD),
                              (WRONG_HASH, WRONG_HASH)]:
            with self.subTest(existing=old and len(old), valid=old == GOOD, download=response == GOOD), \
                    tempfile.TemporaryDirectory() as folder:
                data = Path(folder) / 'data'
                data.mkdir()
                model = data / MODEL['filename']
                config = data / 'qiwo_grammar.yaml'
                config.write_bytes(OFFLINE)
                if old is not None:
                    model.write_bytes(old)
                (data.parent / 'curl.exe').symlink_to(shutil.which('curl'))
                env = {k: v for k, v in os.environ.items()
                       if not k.lower().endswith('proxy') and k != 'QIWO_GRAMMAR_MIRROR'}
                env['NO_PROXY'] = '127.0.0.1'
                Handler.payload = response
                count = len(Handler.requests)
                proc = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-File',
                                       str(output / 'install-grammar.ps1'), '-DataDir', str(data),
                                       '-DownloadUrl', self.mirror + 'model', '-ExpectedSize', str(len(GOOD)),
                                       '-ExpectedSha256', FIXTURE_SHA, '-GrammarConfig', str(output / 'grammar-model.yaml')],
                                      env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(proc.returncode, int(response != GOOD), proc.stdout + proc.stderr)
                self.assertEqual(len(Handler.requests) - count, int(old != GOOD))
                self.assertEqual(model.read_bytes(), GOOD if response == GOOD else old)
                self.assertEqual(config.read_bytes(), (output / 'grammar-model.yaml').read_bytes()
                                 if response == GOOD else OFFLINE)
                self.assertFalse(list(data.glob('.qiwo-grammar.*')))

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
        self.assertIn('Get-FileHash -LiteralPath $model -Algorithm SHA256', helper)
        self.assertIn('(Get-Item -LiteralPath $model).Length -eq $ExpectedSize', helper)
        self.assertIn('.Hash -ieq $ExpectedSha256', helper)
        self.assertRegex(helper, r'(?s)if \(\$reuse\) \{[^}]*skipping download[^}]*\} else \{\s*Get-WanxiangModel\s*\}')
        self.assertLess(helper.index('if ($reuse)'), helper.index('[IO.File]::Replace($configStage'))
        main = text.split('Section "Qiwo"', 1)[1].split('SectionEnd', 1)[0]
        self.assertIn('File /x "qiwo_grammar.yaml"', main)
        self.assertIn(r'${FileExists} "$INSTDIR\data\${QIWO_MODEL_FILENAME}"', main)
        self.assertIn(r'${AndIf} ${FileExists} "$INSTDIR\data\qiwo_grammar.yaml"', main)
        self.assertIn(r'File "data\qiwo_grammar.yaml"', main)
        self.assertIn('GetSystemWebProxy', helper)
        self.assertIn('QIWO_GRAMMAR_MIRROR', helper)
        self.assertIn('finally {', helper)
        print('NSIS sections/functions/LogicLib/IfErrors/optional failure path PASS')
        print('makensis:', shutil.which('makensis') or 'not installed (static validation only)')


if __name__ == '__main__':
    unittest.main(verbosity=2)
