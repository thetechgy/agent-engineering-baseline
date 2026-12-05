"""Literal type assertions for the released Retry and Probe verifiers."""

from pester_probe_admission import SOURCE as PREVIOUS_SOURCE, staged_bytes as previous_staged_bytes


SOURCE = (*PREVIOUS_SOURCE, '.github/scripts/pester_type_admission.py')

RETRY_ARGUMENT = r'''
function __peRetryTypeParameter($node, $command, $element) {
    if ($command -ne 'Should' -or $element.ParameterName -ne 'ExpectedType' -or
        -not ($node.CommandElements.ParameterName -contains 'BeOfType')) { return $false }
    $argument = __peArgument $node 'ExpectedType'
    if ($argument -isnot [System.Management.Automation.Language.ParenExpressionAst]) { return $false }
    $type = __peLoopExpression $argument.Pipeline
    return ($type -is [System.Management.Automation.Language.TypeExpressionAst] -and
        $type.TypeName.FullName -eq 'int')
}
'''

PROFILE_NOTE = b"""
- Retry accepts classic `Should -BeOfType -ExpectedType ([int])`.
- Probe also accepts bare `[bool]` and `[string]` with
  `Should -BeOfType -ExpectedType`.
"""


def staged_bytes(name, raw):
    raw = previous_staged_bytes(name, raw)
    if name == 'EXECUTION-PROFILE.md':
        return raw + PROFILE_NOTE
    if name != 'Runner.ps1':
        return raw

    source = raw.decode()
    replacements = {
        'function __peProbeAssertionParameter($node, $command, $element) {':
            RETRY_ARGUMENT + 'function __peProbeAssertionParameter($node, $command, $element) {',
        "    $type = __peArgument $node 'ExpectedType'":
            """    $type = __peArgument $node 'ExpectedType'
    if ($type -is [System.Management.Automation.Language.StringConstantExpressionAst] -and
        $type.StringConstantType -eq 'BareWord') {
        return $type.Extent.Text -in @('[bool]', '[string]')
    }""",
        '                            -not ($__peProbe -and (__peProbeAssertionParameter $__peNode $__peCommand $__peElement))) {':
            """                            -not ($__peProbe -and (__peProbeAssertionParameter $__peNode $__peCommand $__peElement)) -and
                            -not ($__pePolicy.command -eq 'Get-RetryDelay' -and
                                (__peRetryTypeParameter $__peNode $__peCommand $__peElement))) {""",
    }
    for anchor, replacement in replacements.items():
        if source.count(anchor) != 1:
            raise ValueError('Unreviewed Pester type admission runner anchor')
        source = source.replace(anchor, replacement)
    return source.encode()


def apply(bundle, cases):
    for case in cases:
        task = bundle / 'evals/harbor' / case
        runner = task / 'tests/Runner.ps1'
        runner.write_bytes(staged_bytes(runner.name, runner.read_bytes()))
        document = task / 'environment/input/EXECUTION-PROFILE.md'
        if document.is_file():
            document.write_bytes(staged_bytes(document.name, document.read_bytes()))
