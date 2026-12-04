BeforeAll { Import-Module '/workspace/input/Probe.psm1' -Force }

Describe 'Get-EndpointStatus' {
    It 'returns <TransportResult> for <RequestedTarget>' -ForEach @(
        @{ RequestedTarget = 'First.invalid'; TransportResult = $true }
        @{ RequestedTarget = 'Second.invalid'; TransportResult = $false }
    ) {
        Mock -ModuleName Probe Test-ProbeConnection { $TransportResult }
        $result = Get-EndpointStatus -Target $RequestedTarget
        Should -BeOfType -ActualValue $result.Target -ExpectedType ([string])
        Should -BeOfType -ActualValue $result.Healthy -ExpectedType ([bool])
        $result.Target | Should-BeString $RequestedTarget -CaseSensitive
        if ($TransportResult) {
            $result.Healthy | Should -BeTrue
        } else {
            $result.Healthy | Should -BeFalse
        }
        Should-Invoke -ModuleName Probe Test-ProbeConnection -Times 1 -Exactly -ExclusiveFilter {
            $Target -ceq $RequestedTarget
        }
    }
}
