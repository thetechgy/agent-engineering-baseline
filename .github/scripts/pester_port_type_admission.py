"""Admit classic literal integer type assertions for the Port benchmark."""

from pester_type_admission import SOURCE as PREVIOUS_SOURCE, staged_bytes as previous_staged_bytes


SOURCE = (*PREVIOUS_SOURCE, '.github/scripts/pester_port_type_admission.py')

PROFILE_NOTE = b"""
- Port also accepts classic `Should -BeOfType -ExpectedType ([int])`,
  including an indexed `-ActualValue`.
"""


def staged_bytes(name, raw):
    raw = previous_staged_bytes(name, raw)
    if name == 'EXECUTION-PROFILE.md':
        return raw + PROFILE_NOTE
    if name != 'Runner.ps1':
        return raw

    guard = b"$__pePolicy.command -eq 'Get-RetryDelay' -and\n                                (__peRetryTypeParameter"
    helper = b'function __peRetryTypeParameter('
    if raw.count(guard) != 1 or raw.count(helper) != 1:
        raise ValueError('Unreviewed Pester Port type admission runner anchor')
    return raw.replace(guard, (
        b"$__pePolicy.command -in @('Get-RetryDelay', 'Get-ActivePort') -and\n"
        b"                                (__peLiteralIntTypeParameter"
    )).replace(helper, b'function __peLiteralIntTypeParameter(')


def apply(bundle, cases):
    for case in cases:
        task = bundle / 'evals/harbor' / case
        runner = task / 'tests/Runner.ps1'
        runner.write_bytes(staged_bytes(runner.name, runner.read_bytes()))
        document = task / 'environment/input/EXECUTION-PROFILE.md'
        if document.is_file():
            document.write_bytes(staged_bytes(document.name, document.read_bytes()))
