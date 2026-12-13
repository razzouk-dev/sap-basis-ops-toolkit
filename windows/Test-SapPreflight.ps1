<#
.SYNOPSIS
    Windows preflight check before installing SAP NetWeaver / ABAP Platform (SWPM).

.DESCRIPTION
    Collects live values from the Windows host and compares them with the
    recommendations of the SAP installation guide for Windows and the SAP Notes
    referenced in the output. Every check is isolated: if one check cannot run
    (missing permission, missing cmdlet), it is reported as UNKNOWN and the
    remaining checks continue.

    Exit code: 0 = OK, 1 = WARNING, 2 = CRITICAL, 3 = only UNKNOWN problems.

.PARAMETER InstanceNumber
    Two-digit SAP instance number whose ports are checked (default 00).

.PARAMETER SapDrive
    Drive letter that will hold \usr\sap (default D).

.PARAMETER JsonPath
    Optional path for a JSON report.

.PARAMETER CsvPath
    Optional path for a CSV report.

.PARAMETER Quiet
    Do not print the result table (useful in automation).

.EXAMPLE
    .\Test-SapPreflight.ps1 -InstanceNumber 00 -SapDrive D -JsonPath .\preflight.json

.NOTES
    Works with Windows PowerShell 5.1 and PowerShell 7. Run as Administrator for
    complete results (page file, firewall). Verify the thresholds against the
    current SAP Notes before a customer installation.
#>
#Requires -Version 5.1
[CmdletBinding()]
param(
    [ValidatePattern('^\d{2}$')]
    [string] $InstanceNumber = '00',

    [ValidatePattern('^[A-Za-z]$')]
    [string] $SapDrive = 'D',

    [ValidateRange(1, 4096)]
    [int] $MinRamGB = 16,

    [ValidateRange(1, 100000)]
    [int] $MinFreeGB = 50,

    [string] $JsonPath,
    [string] $CsvPath,
    [switch] $Quiet
)

$ErrorActionPreference = 'Stop'
$script:Results = New-Object System.Collections.Generic.List[object]

function Add-Result {
    param(
        [Parameter(Mandatory)] [string] $Check,
        [Parameter(Mandatory)] [ValidateSet('OK', 'WARNING', 'CRITICAL', 'UNKNOWN')] [string] $Severity,
        [Parameter(Mandatory)] [string] $Message,
        [string] $Recommendation = '',
        [string] $Reference = ''
    )
    $script:Results.Add([pscustomobject]@{
            Severity       = $Severity
            Check          = $Check
            Message        = $Message
            Recommendation = $Recommendation
            Reference      = $Reference
        })
}

function Invoke-Check {
    param(
        [Parameter(Mandatory)] [string] $Name,
        [Parameter(Mandatory)] [scriptblock] $ScriptBlock
    )
    try {
        & $ScriptBlock
    }
    catch {
        Add-Result -Check $Name -Severity 'UNKNOWN' -Message ("Check could not run: {0}" -f $_.Exception.Message) `
            -Recommendation 'Run as Administrator or check that the required Windows feature is installed.'
    }
}

# Shared facts (cheap CIM queries)
$cs = $null
Invoke-Check -Name 'inventory' -ScriptBlock { $script:cs = Get-CimInstance -ClassName Win32_ComputerSystem }
$cs = $script:cs
$ramGB = if ($cs) { [math]::Round($cs.TotalPhysicalMemory / 1GB, 1) } else { 0 }

# --- Operating system -------------------------------------------------------
Invoke-Check -Name 'os' -ScriptBlock {
    $os = Get-CimInstance -ClassName Win32_OperatingSystem
    $build = [int]$os.BuildNumber
    # ProductType 1 = workstation; builds: 17763 = Server 2019, 20348 = Server 2022, 26100 = Server 2025
    if ($os.ProductType -eq 1) {
        Add-Result 'os' 'WARNING' "$($os.Caption) is a client OS - lab/training only" 'Use Windows Server for productive SAP systems.'
    }
    elseif ($build -ge 17763) {
        Add-Result 'os' 'OK' "$($os.Caption) (build $build)" 'Confirm the exact release in the SAP Product Availability Matrix (PAM).'
    }
    else {
        Add-Result 'os' 'WARNING' "$($os.Caption) (build $build) is older than Windows Server 2019" 'Check PAM - an OS upgrade or migration may be required.'
    }
}

# --- CPU / RAM ---------------------------------------------------------------
Invoke-Check -Name 'cpu' -ScriptBlock {
    $n = [int]$cs.NumberOfLogicalProcessors
    $sev = if ($n -ge 2) { 'OK' } else { 'WARNING' }
    Add-Result 'cpu' $sev "$n logical processors (minimum 2)"
}
Invoke-Check -Name 'ram' -ScriptBlock {
    $sev = if ($ramGB -ge $MinRamGB) { 'OK' } else { 'WARNING' }
    Add-Result 'ram' $sev "$ramGB GB RAM (minimum $MinRamGB GB)" 'Size the host with the SAP Quick Sizer.'
}

# --- Page file (SAP Note 1518419) -------------------------------------------
Invoke-Check -Name 'pagefile' -ScriptBlock {
    $usage = @(Get-CimInstance -ClassName Win32_PageFileUsage)
    $pfMB = 0
    foreach ($p in $usage) { $pfMB += [int]$p.AllocatedBaseSize }
    $pfGB = [math]::Round($pfMB / 1024, 1)
    if ($cs.AutomaticManagedPagefile) {
        Add-Result 'pagefile' 'WARNING' "Page file is system-managed (currently $pfGB GB)" `
            'Configure a fixed page file size (initial = maximum) as described in the note.' 'SAP Note 1518419'
    }
    elseif ($pfGB -lt $ramGB) {
        Add-Result 'pagefile' 'WARNING' "Page file $pfGB GB is smaller than RAM ($ramGB GB)" `
            'Size the page file according to the note.' 'SAP Note 1518419'
    }
    else {
        Add-Result 'pagefile' 'OK' "Fixed page file $pfGB GB" '' 'SAP Note 1518419'
    }
}

# --- Power plan --------------------------------------------------------------
Invoke-Check -Name 'powerplan' -ScriptBlock {
    $plan = (& powercfg.exe /getactivescheme 2>&1 | Out-String).Trim()
    # GUIDs: High performance / Ultimate performance (language independent)
    if ($plan -match '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c|e9a42b02-d5df-448d-aa00-03f14749eb61') {
        Add-Result 'powerplan' 'OK' 'Power plan is High/Ultimate performance'
    }
    else {
        Add-Result 'powerplan' 'WARNING' "Active power plan: $plan" 'powercfg /setactive SCHEME_MIN  (High performance)'
    }
}

# --- Hostname (SAP Note 611361) ---------------------------------------------
Invoke-Check -Name 'hostname' -ScriptBlock {
    $hn = $env:COMPUTERNAME
    if ($hn.Length -le 13 -and $hn -match '^[A-Za-z][A-Za-z0-9-]*$') {
        Add-Result 'hostname' 'OK' "Hostname '$hn' ($($hn.Length) characters)" '' 'SAP Note 611361'
    }
    else {
        Add-Result 'hostname' 'CRITICAL' "Hostname '$hn' violates SAP rules (max 13 characters, letters/digits/-, no leading digit)" `
            'Rename the host or install with a virtual hostname.' 'SAP Note 611361'
    }
}
Invoke-Check -Name 'dns' -ScriptBlock {
    $hn = $env:COMPUTERNAME
    $ips = @([System.Net.Dns]::GetHostAddresses($hn) | ForEach-Object { $_.IPAddressToString })
    $real = @($ips | Where-Object { $_ -notlike '127.*' -and $_ -ne '::1' })
    $sev = if ($real.Count -gt 0) { 'OK' } else { 'WARNING' }
    Add-Result 'dns' $sev "$hn resolves to $($ips -join ', ')" 'Create A and PTR records; do not map the hostname to loopback.'
}

# --- Disk --------------------------------------------------------------------
Invoke-Check -Name 'disk' -ScriptBlock {
    $disk = Get-CimInstance -ClassName Win32_LogicalDisk -Filter "DeviceID='$($SapDrive):'"
    if (-not $disk) {
        Add-Result 'disk' 'WARNING' "Drive $($SapDrive): not found" 'Provide a dedicated drive for \usr\sap.'
        return
    }
    $free = [math]::Round($disk.FreeSpace / 1GB, 1)
    $sev = if ($free -ge $MinFreeGB) { 'OK' } else { 'WARNING' }
    Add-Result 'disk' $sev "$($SapDrive): $free GB free (minimum $MinFreeGB GB)"
    if ($disk.FileSystem -notin @('NTFS', 'ReFS')) {
        Add-Result 'filesystem' 'WARNING' "$($SapDrive): uses $($disk.FileSystem)" 'Use NTFS for SAP binaries.'
    }
}

# --- Ports -------------------------------------------------------------------
$nn = $InstanceNumber
$ports = @("32$nn", "33$nn", "36$nn", "5$($nn)13", "5$($nn)14", "80$nn", "443$nn") | ForEach-Object { [int]$_ }

Invoke-Check -Name 'ports' -ScriptBlock {
    $props = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties()
    $listening = @($props.GetActiveTcpListeners() | ForEach-Object { $_.Port })
    $busy = @($ports | Where-Object { $listening -contains $_ })
    if ($busy.Count -gt 0) {
        Add-Result 'ports' 'CRITICAL' "Ports already in use: $($busy -join ', ')" `
            'Choose another instance number or stop the conflicting service (Get-NetTCPConnection -LocalPort <port>).'
    }
    else {
        Add-Result 'ports' 'OK' "All SAP ports for instance $nn are free: $($ports -join ', ')"
    }
}

# --- Firewall ----------------------------------------------------------------
Invoke-Check -Name 'firewall' -ScriptBlock {
    if (-not (Get-Command -Name Get-NetFirewallRule -ErrorAction SilentlyContinue)) {
        Add-Result 'firewall' 'UNKNOWN' 'NetSecurity module not available'
        return
    }
    $allowed = @(Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow |
            Get-NetFirewallPortFilter | ForEach-Object { $_.LocalPort } | ForEach-Object { "$_" })
    $missing = @($ports | Where-Object { $allowed -notcontains "$_" })
    if ($missing.Count -gt 0) {
        Add-Result 'firewall' 'WARNING' "No inbound allow rule for: $($missing -join ', ')" `
            "New-NetFirewallRule -DisplayName 'SAP $nn' -Direction Inbound -Protocol TCP -LocalPort $($ports -join ',') -Action Allow"
    }
    else {
        Add-Result 'firewall' 'OK' 'Inbound rules exist for all SAP ports'
    }
}

# --- Time sync ---------------------------------------------------------------
Invoke-Check -Name 'time_sync' -ScriptBlock {
    $svc = Get-Service -Name W32Time -ErrorAction SilentlyContinue
    if (-not $svc) {
        Add-Result 'time_sync' 'UNKNOWN' 'Windows Time service not found'
    }
    elseif ($svc.Status -ne 'Running') {
        Add-Result 'time_sync' 'WARNING' "Windows Time service is $($svc.Status)" 'Start-Service W32Time; configure the domain hierarchy or NTP (w32tm /config).'
    }
    else {
        Add-Result 'time_sync' 'OK' 'Windows Time service is running'
    }
}

# --- Output ------------------------------------------------------------------
$order = @{ CRITICAL = 0; WARNING = 1; UNKNOWN = 2; OK = 3 }
$sorted = @($script:Results | Sort-Object -Property @{ Expression = { $order[$_.Severity] } })

if (-not $Quiet) {
    $sorted | Format-Table -Property Severity, Check, Message -AutoSize -Wrap | Out-String -Width 200 | Write-Output
}
if ($JsonPath) {
    $dir = Split-Path -Path $JsonPath -Parent
    if ($dir -and -not (Test-Path -Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    ConvertTo-Json -InputObject $sorted -Depth 3 | Set-Content -Path $JsonPath -Encoding UTF8
}
if ($CsvPath) {
    $sorted | Export-Csv -Path $CsvPath -NoTypeInformation -Encoding UTF8
}

$severities = @($script:Results | ForEach-Object { $_.Severity })
if ($severities -contains 'CRITICAL') { exit 2 }
if ($severities -contains 'WARNING') { exit 1 }
if ($severities -contains 'UNKNOWN') { exit 3 }
exit 0
