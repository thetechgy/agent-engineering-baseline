"""Successor admission for the released Pester benchmark verifier."""

PURPOSE = 'benchmark-1730-admission'
PROFILE = 'pester-pilot-v6'
SOURCE = (
    '.github/scripts/pester_benchmark_admission.py',
    '.github/scripts/pester_static_templates.py',
)

COUNTED_LOOP = r'''
function __peLoopExpression($pipeline) {
    if ($pipeline -is [System.Management.Automation.Language.PipelineAst] -and
        $pipeline.PipelineElements.Count -eq 1 -and
        $pipeline.PipelineElements[0] -is [System.Management.Automation.Language.CommandExpressionAst] -and
        -not $pipeline.PipelineElements[0].Redirections.Count) {
        $pipeline.PipelineElements[0].Expression
    }
}

function __peCountedLoop($loop) {
    $init = $loop.Initializer
    $condition = __peLoopExpression $loop.Condition
    $iterator = __peLoopExpression $loop.Iterator
    return (-not $loop.Label -and
        $init -is [System.Management.Automation.Language.AssignmentStatementAst] -and
        $init.Operator -eq 'Equals' -and
        $init.Left -is [System.Management.Automation.Language.VariableExpressionAst] -and
        $init.Left.VariablePath.IsUnqualified -and
        $init.Right -is [System.Management.Automation.Language.CommandExpressionAst] -and
        -not $init.Right.Redirections.Count -and
        $init.Right.Expression -is [System.Management.Automation.Language.ConstantExpressionAst] -and
        $init.Right.Expression.Value -is [int] -and $init.Right.Expression.Value -eq 0 -and
        $condition -is [System.Management.Automation.Language.BinaryExpressionAst] -and
        $condition.Operator -eq 'Ilt' -and
        $condition.Left -is [System.Management.Automation.Language.VariableExpressionAst] -and
        $condition.Left.VariablePath.UserPath -eq $init.Left.VariablePath.UserPath -and
        $condition.Right -is [System.Management.Automation.Language.MemberExpressionAst] -and
        -not $condition.Right.Static -and
        $condition.Right.Expression -is [System.Management.Automation.Language.VariableExpressionAst] -and
        $condition.Right.Expression.VariablePath.IsUnqualified -and
        $condition.Right.Member -is [System.Management.Automation.Language.StringConstantExpressionAst] -and
        $condition.Right.Member.Value -in @('Count', 'Length') -and
        $iterator -is [System.Management.Automation.Language.UnaryExpressionAst] -and
        $iterator.TokenKind -eq 'PostfixPlusPlus' -and
        $iterator.Child -is [System.Management.Automation.Language.VariableExpressionAst] -and
        $iterator.Child.VariablePath.UserPath -eq $init.Left.VariablePath.UserPath)
}
'''

PROFILE_NOTE = b"""
Released benchmark admission

- Retry and Probe test names also accept bare `<Key>` placeholders for keys
  present in every inline literal hashtable row of the same block's `-ForEach`
  (or `It -TestCases`). Additional keys require inline rows. Title expressions
  remain unsupported.
- Retry tests can pass a literal script block to `Should-Throw -ScriptBlock`.
- Port tests can use `[long]`/`[int64]` casts on integer literals, ordered
  `Should-ContainCollection`, and counted loops of the form
  `for ($i = 0; $i -lt $items.Count; $i++)` (also `.Length`).
"""


def runner_bytes(raw):
    from pester_static_templates import STATIC_ROW_FIELDS

    source = raw.decode()

    def replace(anchor, replacement):
        nonlocal source
        if source.count(anchor) != 1:
            raise ValueError('Unreviewed Pester admission runner anchor')
        source = source.replace(anchor, replacement)

    anchor = "$__peResult = @{ status = 'infrastructure_error'; code = 'runner'; }"
    replace(anchor, STATIC_ROW_FIELDS + COUNTED_LOOP + anchor)
    anchor = "            if ($__peKinds -notcontains $__peKind) { throw 'admission' }"
    replace(anchor, """            # FindAll still checks every descendant of the admitted loop.
            if ($__peKind -eq 'ForStatementAst' -and $__pePolicy.command -eq 'Get-ActivePort' -and
                (__peCountedLoop $__peNode)) { continue }
""" + anchor)
    anchor = "                if ($__peNode.TypeName.FullName -notin @('int',"
    replace(anchor, """                if ($__pePolicy.command -eq 'Get-ActivePort' -and
                    $__peKind -eq 'TypeConstraintAst' -and
                    $__peNode.Parent -is [System.Management.Automation.Language.ConvertExpressionAst] -and
                    $__peNode.Parent.Child -is [System.Management.Automation.Language.ConstantExpressionAst] -and
                    $__peNode.Parent.Child.Value -is [int] -and
                    $__peNode.TypeName.FullName -in @('long', 'int64')) { continue }
""" + anchor)
    anchor = "            if ($__peKind -eq 'UnaryExpressionAst' -and $__peNode.TokenKind -notin"
    replace(anchor, """            if ($__peKind -eq 'UnaryExpressionAst' -and
                $__peNode.TokenKind -eq 'PostfixPlusPlus' -and
                $__peNode.Parent.Parent.Parent -is [System.Management.Automation.Language.ForStatementAst] -and
                $__peNode -eq (__peLoopExpression $__peNode.Parent.Parent.Parent.Iterator)) { continue }
""" + anchor)
    anchor = "        $__peAssertParameters = @("
    replace(anchor, """        if ($__pePolicy.command -eq 'Get-ActivePort') { $__peAssertions += 'Should-ContainCollection' }
""" + anchor)
    anchor = "                        if ($__peAssertions -contains $__peCommand -and $__peAssertParameters -notcontains $__peElement.ParameterName) { throw 'admission' }"
    replace(anchor, """                        $__peThrowBlock = $__pePolicy.command -eq 'Get-RetryDelay' -and
                            $__peCommand -eq 'Should-Throw' -and $__peElement.ParameterName -eq 'ScriptBlock' -and
                            (__peArgument $__peNode 'ScriptBlock') -is [System.Management.Automation.Language.ScriptBlockExpressionAst]
                        if ($__peAssertions -contains $__peCommand -and
                            $__peAssertParameters -notcontains $__peElement.ParameterName -and -not $__peThrowBlock) { throw 'admission' }""")
    anchor = "                            foreach ($__peField in @($__pePolicy.properties) + @('_')) {"
    replace(anchor, """                            $__peFields = @($__pePolicy.properties) + @('_')
                            if ($__peText.Contains('<') -and $__pePolicy.command -in @('Get-RetryDelay', 'Get-EndpointStatus')) {
                                $__peFields += @(__peStaticRowFields $__peNode $__peCommand)
                            }
                            foreach ($__peField in $__peFields) {""")
    return source.encode()


def staged_bytes(name, raw):
    if name == 'Runner.ps1':
        return runner_bytes(raw)
    if name == 'EXECUTION-PROFILE.md':
        return raw + PROFILE_NOTE
    return raw


def apply(bundle, cases):
    for case in cases:
        task = bundle / 'evals/harbor' / case
        runner = task / 'tests/Runner.ps1'
        runner.write_bytes(runner_bytes(runner.read_bytes()))
        document = task / 'environment/input/EXECUTION-PROFILE.md'
        if document.is_file():
            document.write_bytes(document.read_bytes() + PROFILE_NOTE)
