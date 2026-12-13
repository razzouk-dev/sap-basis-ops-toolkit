# Pester 5 tests: Test-SapPreflight.ps1 runs on the real Windows host.

BeforeDiscovery {
    $script:onWindows = ($PSVersionTable.PSVersion.Major -lt 6) -or $IsWindows
}

BeforeAll {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
    $script:PreflightScript = Join-Path $repoRoot 'windows/Test-SapPreflight.ps1'
}

Describe 'Test-SapPreflight' -Skip:(-not $script:onWindows) {
    BeforeAll {
        $script:json = Join-Path ([System.IO.Path]::GetTempPath()) ("preflight_{0}.json" -f [guid]::NewGuid())
        $drive = $env:SystemDrive.TrimEnd(':')
        & pwsh -NoProfile -NonInteractive -File $script:PreflightScript -SapDrive $drive -JsonPath $script:json -Quiet | Out-Null
        $script:exitCode = $LASTEXITCODE
        $script:results = Get-Content $script:json -Raw | ConvertFrom-Json
    }

    It 'exits with a Nagios-style code' {
        $script:exitCode | Should -BeIn @(0, 1, 2, 3)
    }

    It 'writes a JSON report with all core checks' {
        $checks = @($script:results | ForEach-Object Check)
        foreach ($c in 'os', 'cpu', 'ram', 'pagefile', 'hostname', 'disk', 'ports', 'time_sync') {
            $checks | Should -Contain $c
        }
    }

    It 'uses only known severities' {
        $script:results | ForEach-Object { $_.Severity | Should -BeIn @('OK', 'WARNING', 'CRITICAL', 'UNKNOWN') }
    }

    It 'exit code matches the worst severity' {
        $sev = @($script:results | ForEach-Object Severity)
        $expected = if ($sev -contains 'CRITICAL') { 2 } elseif ($sev -contains 'WARNING') { 1 } elseif ($sev -contains 'UNKNOWN') { 3 } else { 0 }
        $script:exitCode | Should -Be $expected
    }

    It 'rejects an invalid instance number' {
        & pwsh -NoProfile -NonInteractive -File $script:PreflightScript -InstanceNumber 'abc' -Quiet 2>&1 | Out-Null
        $LASTEXITCODE | Should -Not -Be 0
    }
}
