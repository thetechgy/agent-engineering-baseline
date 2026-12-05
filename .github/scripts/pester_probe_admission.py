"""Probe-specific admission for the current released Pester benchmark verifier."""

from pester_benchmark_admission import SOURCE as PREVIOUS_SOURCE, staged_bytes as previous_staged_bytes


SOURCE = (*PREVIOUS_SOURCE, '.github/scripts/pester_probe_admission.py')

PROBE_ARGUMENTS = r'''
function __peProbeAssertionParameter($node, $command, $element) {
    $name = $element.ParameterName
    if ($command -eq 'Should-Invoke' -and $name -eq 'ExclusiveFilter') {
        # The recursive AST walk still checks the entire filter body.
        return (__peArgument $node 'ExclusiveFilter') -is [System.Management.Automation.Language.ScriptBlockExpressionAst]
    }
    if ($command -ne 'Should') { return $false }
    if ($name -in @('BeTrue', 'BeFalse')) { return $null -eq $element.Argument }
    if ($name -ne 'ExpectedType' -or -not ($node.CommandElements.ParameterName -contains 'BeOfType')) {
        return $false
    }
    $type = __peArgument $node 'ExpectedType'
    if ($type -is [System.Management.Automation.Language.ParenExpressionAst]) {
        $type = __peLoopExpression $type.Pipeline
    }
    return ($type -is [System.Management.Automation.Language.TypeExpressionAst] -and
        $type.TypeName.FullName -in @('bool', 'string'))
}

function __peProbeModuleFirstDependency($node) {
    $moduleParameter = $node.CommandElements[1]
    if ($moduleParameter -is [System.Management.Automation.Language.CommandParameterAst] -and
        $moduleParameter.ParameterName -eq 'ModuleName') {
        $targetIndex = if ($null -ne $moduleParameter.Argument) { 2 } else { 3 }
        return $node.CommandElements[$targetIndex]
    }
}
'''

PROFILE_NOTE = b"""
- Probe also supports classic `Should -BeTrue` and `Should -BeFalse`, and
  `Should -BeOfType -ExpectedType` with literal `[bool]` or `[string]`.
- Probe accepts a literal script block for `Should-Invoke -ExclusiveFilter`.
  `Mock` and `Should-Invoke` accept the literal dependency immediately after
  a leading `-ModuleName Probe`. The same target and filter restrictions apply.
"""


def staged_bytes(name, raw):
    raw = previous_staged_bytes(name, raw)
    if name == 'EXECUTION-PROFILE.md':
        return raw + PROFILE_NOTE
    if name != 'Runner.ps1':
        return raw

    source = raw.decode()
    replacements = {
        "$__peResult = @{ status = 'infrastructure_error'; code = 'runner'; }":
            PROBE_ARGUMENTS + "$__peResult = @{ status = 'infrastructure_error'; code = 'runner'; }",
        "    if ($__peSubject -notin @('Subject.ps1', 'Probe.psm1')) { throw 'profile' }":
            """    if ($__peSubject -notin @('Subject.ps1', 'Probe.psm1')) { throw 'profile' }
    $__peProbe = $__pePolicy.command -eq 'Get-EndpointStatus' -and $__pePolicy.module -eq 'Probe'""",
        "                        if ($__peAssertions -contains $__peCommand -and\n"
        "                            $__peAssertParameters -notcontains $__peElement.ParameterName -and -not $__peThrowBlock) { throw 'admission' }":
            """                        if ($__peAssertions -contains $__peCommand -and
                            $__peAssertParameters -notcontains $__peElement.ParameterName -and -not $__peThrowBlock -and
                            -not ($__peProbe -and (__peProbeAssertionParameter $__peNode $__peCommand $__peElement))) {
                            throw 'admission'
                        }""",
        "                    $__peArgument = __peArgument $__peNode 'CommandName' -Positional:(-not $__peInvoke)":
            """                    $__peArgument = __peArgument $__peNode 'CommandName' -Positional:(-not $__peInvoke)
                    if ($null -eq $__peArgument -and $__peProbe -and $__peCommand -in @('Mock', 'Should-Invoke')) {
                        # The existing literal dependency and module checks apply to this order too.
                        $__peArgument = __peProbeModuleFirstDependency $__peNode
                    }""",
    }
    for anchor, replacement in replacements.items():
        if source.count(anchor) != 1:
            raise ValueError('Unreviewed Probe admission runner anchor')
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
