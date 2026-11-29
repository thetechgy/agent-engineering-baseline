"""Observe the comparison skill inventory from the actual Codex tool process."""

import hashlib
import json
from pathlib import Path


def inventory(root):
    files = {}
    for item in sorted(root.rglob('*')):
        if item.is_symlink():
            raise ValueError('Symlink in skill bundle')
        if item.is_file():
            with item.open('rb') as stream:
                files[item.relative_to(root).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return files


if __name__ == '__main__':
    roots = {'workspace': Path('/workspace/skills'), 'codex': Path('/home/agent/.agents/skills')}
    observed = {label: inventory(root) for label, root in roots.items()}
    with Path('/logs/agent/runner-comparison-skills.json').open('x') as target:
        json.dump(observed, target, sort_keys=True)
