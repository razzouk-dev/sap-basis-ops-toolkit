# Pester 5 tests: Get-SapInstanceStatus.ps1 against the Python mock sapstartsrv.
# Run: Invoke-Pester -Path tests/powershell -Output Detailed
#
# The script is invoked in-process with hashtable splatting, so a parameter or
# runtime error surfaces with its real message instead of only "exit code 1".

BeforeAll {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
    $script:StatusScript = Join-Path $repoRoot 'windows/Get-SapInstanceStatus.ps1'
    $script:MockScript = Join-Path $repoRoot 'tests/mock_sapstartsrv.py'

    # On Windows 'python3' may be the Microsoft Store stub, so prefer 'python' there.
    $candidates = if (($PSVersionTable.PSVersion.Major -lt 6) -or $IsWindows) { @('python', 'python3') } else { @('python3', 'python') }
    $script:PythonExe = $null
    foreach ($name in $candidates) {
        $cmd = Get-Command -Name $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($cmd) { $script:PythonExe = $cmd.Source; break }
    }
    if (-not $script:PythonExe) { throw 'python not found on PATH' }

    function Start-SapMock {
        param([Parameter(Mandatory)] [string] $Scenario)
        $portFile = Join-Path ([System.IO.Path]::GetTempPath()) ("sapmock_{0}.txt" -f [guid]::NewGuid())
        $proc = Start-Process -FilePath $script:PythonExe -PassThru `
            -ArgumentList @("`"$script:MockScript`"", '--port', '0', '--scenario', $Scenario, '--port-file', "`"$portFile`"")
        $deadline = (Get-Date).AddSeconds(30)
        $port = 0
        while ($port -eq 0 -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 200
            if (Test-Path -Path $portFile) {
                $text = Get-Content -Path $portFile -Raw -ErrorAction SilentlyContinue
                if ($text -match '^\s*(\d+)\s*$') { $port = [int]$Matches[1] }
            }
        }
        if ($port -eq 0) { throw "mock sapstartsrv did not start within 30 seconds (python: $script:PythonExe)" }
        [pscustomobject]@{ Process = $proc; Port = $port }
    }

    function Invoke-SapStatus {
        param([Parameter(Mandatory)] [hashtable] $Parameters)
        $global:LASTEXITCODE = 0
        # Capture output, warnings and errors as text; 'exit N' inside the script sets $LASTEXITCODE.
        $text = & $script:StatusScript @Parameters *>&1 | Out-String
        [pscustomobject]@{ ExitCode = $global:LASTEXITCODE; Output = $text }
    }
}

Describe 'Get-SapInstanceStatus' {
    Context 'degraded instance' {
        BeforeAll { $script:MockBusy = Start-SapMock -Scenario 'busy' }
        AfterAll { if ($script:MockBusy) { Stop-Process -Id $script:MockBusy.Process.Id -Force -ErrorAction SilentlyContinue } }

        It 'returns exit code 2 when a process is GRAY' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockBusy.Port; AsJson = $true }
            $r.ExitCode | Should -Be 2 -Because $r.Output
        }

        It 'reports every process with its status as JSON' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockBusy.Port; AsJson = $true }
            $json = $r.Output | ConvertFrom-Json
            @($json.Processes).Count | Should -Be 4 -Because $r.Output
            ($json.Processes | Where-Object Process -EQ 'icman').Status | Should -Be 'GRAY'
            ($json.Processes | Where-Object Process -EQ 'disp+work').Status | Should -Be 'YELLOW'
        }

        It 'reads the work process table' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockBusy.Port; WorkProcesses = $true; AsJson = $true }
            $json = $r.Output | ConvertFrom-Json
            @($json.WorkProcesses).Count | Should -Be 8 -Because $r.Output
            ($json.WorkProcesses | Where-Object No -EQ '0').Program | Should -Be 'ZFI_OPEN_ITEMS_REPORT'
        }
    }

    Context 'healthy instance' {
        BeforeAll { $script:MockOk = Start-SapMock -Scenario 'ok' }
        AfterAll { if ($script:MockOk) { Stop-Process -Id $script:MockOk.Process.Id -Force -ErrorAction SilentlyContinue } }

        It 'returns exit code 0 when all processes are GREEN' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockOk.Port }
            $r.ExitCode | Should -Be 0 -Because $r.Output
            $r.Output | Should -Match 'disp\+work'
        }
    }

    Context 'unreachable host' {
        It 'returns exit code 2 and reports UNREACHABLE' {
            $m = Start-SapMock -Scenario 'ok'
            Stop-Process -Id $m.Process.Id -Force
            Start-Sleep -Milliseconds 500
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $m.Port; TimeoutSec = 3; AsJson = $true }
            $r.ExitCode | Should -Be 2 -Because $r.Output
            $r.Output | Should -Match 'UNREACHABLE'
        }
    }
}
