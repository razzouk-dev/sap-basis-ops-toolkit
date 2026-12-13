# Pester 5 tests: Get-SapInstanceStatus.ps1 against the Python mock sapstartsrv.
# Run: Invoke-Pester -Path tests/powershell -Output Detailed

BeforeAll {
    $repo = Resolve-Path (Join-Path $PSScriptRoot '..' '..')
    $script:Script = Join-Path $repo 'windows' 'Get-SapInstanceStatus.ps1'
    $script:Mock = Join-Path $repo 'tests' 'mock_sapstartsrv.py'
    # On Windows 'python3' may be the Microsoft Store stub, so prefer 'python' there.
    $names = if (($PSVersionTable.PSVersion.Major -lt 6) -or $IsWindows) { @('python', 'python3') } else { @('python3', 'python') }
    $script:Python = $names | ForEach-Object { Get-Command $_ -CommandType Application -ErrorAction SilentlyContinue } | Select-Object -First 1
    if (-not $script:Python) { throw 'python not found' }

    function Start-Mock([string] $Scenario) {
        $portFile = Join-Path ([System.IO.Path]::GetTempPath()) ("sapmock_{0}.txt" -f [guid]::NewGuid())
        $proc = Start-Process -FilePath $script:Python.Source -ArgumentList @($script:Mock, '--port', '0', '--scenario', $Scenario, '--port-file', $portFile) -PassThru
        $deadline = (Get-Date).AddSeconds(30)
        $port = 0
        while ($port -eq 0 -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 200
            if (Test-Path $portFile) {
                $text = (Get-Content -Path $portFile -Raw -ErrorAction SilentlyContinue)
                if ($text -match '^\s*(\d+)\s*$') { $port = [int]$Matches[1] }
            }
        }
        if ($port -eq 0) { throw 'mock sapstartsrv did not start within 30 seconds' }
        [pscustomobject]@{ Process = $proc; Port = $port }
    }

    function Invoke-Status([string[]] $Arguments) {
        $out = & pwsh -NoProfile -NonInteractive -File $script:Script @Arguments 2>&1 | Out-String
        [pscustomobject]@{ ExitCode = $LASTEXITCODE; Output = $out }
    }
}

Describe 'Get-SapInstanceStatus' {
    Context 'degraded instance' {
        BeforeAll { $script:mockBusy = Start-Mock 'busy' }
        AfterAll { Stop-Process -Id $script:mockBusy.Process.Id -Force -ErrorAction SilentlyContinue }

        It 'returns exit code 2 when a process is GRAY' {
            $r = Invoke-Status @('-ComputerName', '127.0.0.1', '-Port', $script:mockBusy.Port, '-AsJson')
            $r.ExitCode | Should -Be 2
        }

        It 'reports every process with its status as JSON' {
            $r = Invoke-Status @('-ComputerName', '127.0.0.1', '-Port', $script:mockBusy.Port, '-AsJson')
            $json = ($r.Output | ConvertFrom-Json)
            $json.Processes.Count | Should -Be 4
            ($json.Processes | Where-Object Process -eq 'icman').Status | Should -Be 'GRAY'
            ($json.Processes | Where-Object Process -eq 'disp+work').Status | Should -Be 'YELLOW'
        }

        It 'reads the work process table' {
            $r = Invoke-Status @('-ComputerName', '127.0.0.1', '-Port', $script:mockBusy.Port, '-WorkProcesses', '-AsJson')
            $json = ($r.Output | ConvertFrom-Json)
            $json.WorkProcesses.Count | Should -Be 8
            ($json.WorkProcesses | Where-Object No -eq '0').Program | Should -Be 'ZFI_OPEN_ITEMS_REPORT'
        }
    }

    Context 'healthy instance' {
        BeforeAll { $script:mockOk = Start-Mock 'ok' }
        AfterAll { Stop-Process -Id $script:mockOk.Process.Id -Force -ErrorAction SilentlyContinue }

        It 'returns exit code 0 when all processes are GREEN' {
            $r = Invoke-Status @('-ComputerName', '127.0.0.1', '-Port', $script:mockOk.Port)
            $r.ExitCode | Should -Be 0
            $r.Output | Should -Match 'disp\+work'
        }
    }

    Context 'unreachable host' {
        It 'returns exit code 2 and reports UNREACHABLE' {
            $m = Start-Mock 'ok'
            Stop-Process -Id $m.Process.Id -Force
            Start-Sleep -Milliseconds 500
            $r = Invoke-Status @('-ComputerName', '127.0.0.1', '-Port', $m.Port, '-TimeoutSec', '3', '-AsJson')
            $r.ExitCode | Should -Be 2
            $r.Output | Should -Match 'UNREACHABLE'
        }
    }
}
