BeforeAll { Import-Module '/workspace/input/Probe.psm1' -Force }

Describe 'Get-EndpointStatus' {
    It 'returns <TransportResult> for <RequestedTarget>' -ForEach @(
        @{ RequestedTarget = 'First.invalid'; TransportResult = $true }
        @{ RequestedTarget = 'Second.invalid'; TransportResult = $false }
    ) {
        Mock Test-ProbeConnection { $TransportResult } -ModuleName Probe
        $result = Get-EndpointStatus -Target $RequestedTarget
        $result.Target | Should-BeString $RequestedTarget -CaseSensitive
        $result.Healthy | Should-Be $TransportResult
        Should-Invoke Test-ProbeConnection -ModuleName Probe -Times 1 -Exactly -ParameterFilter {
            $Target -ceq $RequestedTarget
        }
    }
}
