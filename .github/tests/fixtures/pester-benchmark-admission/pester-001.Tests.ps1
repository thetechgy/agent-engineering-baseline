BeforeAll { . '/workspace/input/Subject.ps1' }

Describe 'Get-ActivePort' {
    It 'orders distinct enabled ports and returns integers' {
        $actual = @(Get-ActivePort -Endpoint @(
            @{ Port = [long] 443; Enabled = $true }
            @{ Port = '100'; Enabled = $true }
            @{ Port = '23'; Enabled = $false }
            @{ Port = '80'; Enabled = $true }
            @{ Port = '0443'; Enabled = $true }
        ))
        $expected = @(80, 100, 443)
        Should-BeCollection -Actual $actual -Count $expected.Count
        Should-ContainCollection -Actual $actual -Expected $expected
        for ($index = 0; $index -lt $expected.Count; $index++) {
            Should -BeOfType -ExpectedType ([int]) -ActualValue $actual[$index]
        }
    }
}
