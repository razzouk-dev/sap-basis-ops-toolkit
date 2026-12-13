# Pester 5 tests: Get-SapInstanceStatus.ps1 against the Python mock sapstartsrv.
# Run: Invoke-Pester -Path tests/powershell -Output Detailed
#
# The script runs in its own pwsh process (like in production). On failure the
# assertion message contains exit code, stdout and stderr of that process.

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
        # Runs the script in its own pwsh process: exit code and output come straight
        # from the process, exactly as an operator or a monitoring system would see them.
        param([Parameter(Mandatory)] [hashtable] $Parameters)
        $argList = @('-NoProfile', '-NonInteractive', '-File', "`"$script:StatusScript`"")
        foreach ($key in $Parameters.Keys) {
            $value = $Parameters[$key]
            if ($value -is [bool]) {
                if ($value) { $argList += "-$key" }
            }
            else {
                $argList += "-$key"
                $argList += "$value"
            }
        }
        $pwshExe = (Get-Process -Id $PID).Path
        $outFile = [System.IO.Path]::GetTempFileName()
        $errFile = [System.IO.Path]::GetTempFileName()
        try {
            $proc = Start-Process -FilePath $pwshExe -ArgumentList $argList -NoNewWindow -Wait -PassThru `
                -RedirectStandardOutput $outFile -RedirectStandardError $errFile
            $stdout = Get-Content -Path $outFile -Raw
            $stderr = Get-Content -Path $errFile -Raw
            [pscustomobject]@{
                ExitCode = $proc.ExitCode
                Output   = "$stdout"
                Errors   = "$stderr"
                All      = "exit=$($proc.ExitCode)`nSTDOUT:`n$stdout`nSTDERR:`n$stderr"
            }
        }
        finally {
            Remove-Item -Path $outFile, $errFile -ErrorAction SilentlyContinue
        }
    }
}

Describe 'Get-SapInstanceStatus' {
    Context 'degraded instance' {
        BeforeAll { $script:MockBusy = Start-SapMock -Scenario 'busy' }
        AfterAll { if ($script:MockBusy) { Stop-Process -Id $script:MockBusy.Process.Id -Force -ErrorAction SilentlyContinue } }

        It 'returns exit code 2 when a process is GRAY' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockBusy.Port; AsJson = $true }
            $r.ExitCode | Should -Be 2 -Because $r.All
        }

        It 'reports every process with its status as JSON' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockBusy.Port; AsJson = $true }
            $json = $r.Output | ConvertFrom-Json
            @($json.Processes).Count | Should -Be 4 -Because $r.All
            ($json.Processes | Where-Object Process -EQ 'icman').Status | Should -Be 'GRAY'
            ($json.Processes | Where-Object Process -EQ 'disp+work').Status | Should -Be 'YELLOW'
        }

        It 'reads the work process table' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockBusy.Port; WorkProcesses = $true; AsJson = $true }
            $json = $r.Output | ConvertFrom-Json
            @($json.WorkProcesses).Count | Should -Be 8 -Because $r.All
            ($json.WorkProcesses | Where-Object No -EQ '0').Program | Should -Be 'ZFI_OPEN_ITEMS_REPORT'
        }
    }

    Context 'healthy instance' {
        BeforeAll { $script:MockOk = Start-SapMock -Scenario 'ok' }
        AfterAll { if ($script:MockOk) { Stop-Process -Id $script:MockOk.Process.Id -Force -ErrorAction SilentlyContinue } }

        It 'returns exit code 0 when all processes are GREEN' {
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $script:MockOk.Port }
            $r.ExitCode | Should -Be 0 -Because $r.All
            $r.Output | Should -Match 'disp\+work' -Because $r.All
        }
    }

    Context 'unreachable host' {
        It 'returns exit code 2 and reports UNREACHABLE' {
            $m = Start-SapMock -Scenario 'ok'
            Stop-Process -Id $m.Process.Id -Force
            Start-Sleep -Milliseconds 500
            $r = Invoke-SapStatus @{ ComputerName = '127.0.0.1'; Port = $m.Port; TimeoutSec = 3; AsJson = $true }
            $r.ExitCode | Should -Be 2 -Because $r.All
            ($r.Output + $r.Errors) | Should -Match 'UNREACHABLE' -Because $r.All
        }
    }
}
