BeforeAll { . '/workspace/input/Subject.ps1' }

Describe 'Get-RetryDelay' {
    It 'uses <BaseMilliseconds> as the base for attempt <Attempt>' -ForEach @(
        @{ BaseMilliseconds = 15; Attempt = 3; Expected = 60 }
        @{ BaseMilliseconds = 21; Attempt = 4; Expected = 168 }
    ) {
        $result = Get-RetryDelay -Attempt $Attempt -BaseMilliseconds $BaseMilliseconds
        $result | Should -BeOfType -ExpectedType ([int])
        $result | Should-Be $Expected
    }

    It 'rejects <InvalidAttempt>' -TestCases @(
        @{ InvalidAttempt = 0 }
        @{ InvalidAttempt = 5 }
    ) {
        Should-Throw -ExceptionType ([System.ArgumentOutOfRangeException]) -ScriptBlock {
            Get-RetryDelay -Attempt $InvalidAttempt
        }
    }
}
