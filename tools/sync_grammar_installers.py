#!/usr/bin/env python3
"""Generate offline installer metadata/helpers from the shared grammar catalog."""
import argparse
import json
from pathlib import Path
import shlex

ROOT = Path(__file__).resolve().parents[2]
BEGIN = '# BEGIN GENERATED QIWO GRAMMAR'
END = '# END GENERATED QIWO GRAMMAR'


def outputs():
    catalog = json.loads((ROOT / 'qiwo-releases/updates/grammar-models.json').read_text())
    model = catalog['models'][0]
    assert model['id'] == 'wanxiang-lts-zh-hans'
    assert len(model['sha256']) == 64 and model['size'] > 0
    config = 'grammar:\n' + ''.join(f'  {k}: {v}\n' for k, v in model['grammar_config'].items())
    constants = '\n'.join(f'QIWO_MODEL_{key}={shlex.quote(str(model[field]))}' for key, field in
                          [('FILENAME', 'filename'), ('SIZE', 'size'), ('SHA256', 'sha256'), ('URL', 'url')])
    template = (ROOT / 'qiwo-releases/tools/templates/grammar-install.sh').read_text()
    block = BEGIN + '\n' + template.replace('@CONSTANTS@', constants).replace('@CONFIG@', config.rstrip()) + END
    result = {}
    for relative in ['qiwo-ibus/install-linux.sh', 'qiwo-mac/scripts/install-from-release.sh']:
        path = ROOT / relative
        text = path.read_text()
        if BEGIN in text:
            text = text[:text.index(BEGIN)] + block + text[text.index(END) + len(END):]
        else:
            text = text.replace('\nusage() {', '\n' + block + '\n\nusage() {', 1)
        result[path] = text
    nsh = '; Generated from qiwo-releases/updates/grammar-models.json\n'
    for key, field in [('FILENAME', 'filename'), ('SHA256', 'sha256'), ('URL', 'url')]:
        nsh += f'!define QIWO_MODEL_{key} "{model[field]}"\n'
    nsh += f'!define QIWO_MODEL_SIZE {model["size"]}\n'
    result[ROOT / 'qiwo-win/output/grammar-model.nsh'] = nsh
    result[ROOT / 'qiwo-win/output/grammar-model.yaml'] = config
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    for path, text in outputs().items():
        if args.check:
            if not path.exists() or path.read_text() != text:
                raise SystemExit(f'Stale generated installer: {path}')
        else:
            path.write_text(text)
    print('Grammar catalog/installer synchronization PASS')


if __name__ == '__main__':
    main()
