<#
.SYNOPSIS
    Queries SAP instances through the sapstartsrv SOAP interface (port 5<NN>13).

.DESCRIPTION
    PowerShell counterpart of 'sapcontrol -function GetProcessList' for one or
    more hosts. Returns one object per SAP process; with -WorkProcesses also the
    ABAP work process table (like SM50). Works with Windows PowerShell 5.1 and
    PowerShell 7 on Windows and Linux.

    Exit code: 0 = all processes GREEN, 1 = YELLOW found, 2 = RED/GRAY or host
    not reachable.

.PARAMETER ComputerName
    One or more hosts running sapstartsrv.

.PARAMETER InstanceNumber
    Two-digit SAP instance number (default 00 -> port 50013).

.PARAMETER Port
    Overrides the port derived from the instance number (SSH tunnel, Docker).

.PARAMETER Credential
    <sid>adm credential, required for protected methods such as ABAPGetWPTable.

.PARAMETER UseHttps
    Use HTTPS (default port 5<NN>14).

.PARAMETER WorkProcesses
    Also query the ABAP work process table.

.PARAMETER AsJson
    Write the result as JSON instead of objects.

.EXAMPLE
    .\Get-SapInstanceStatus.ps1 -ComputerName sapapp01,sapapp02 -InstanceNumber 00

.EXAMPLE
    $cred = Get-Credential a4hadm
    .\Get-SapInstanceStatus.ps1 -ComputerName vhcala4hci -Credential $cred -WorkProcesses
#>
#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string[]] $ComputerName,

    [ValidatePattern('^\d{2}$')]
    [string] $InstanceNumber = '00',

    [ValidateRange(1, 65535)]
    [int] $Port,

    [pscredential] $Credential,

    [switch] $UseHttps,

    [switch] $WorkProcesses,

    [switch] $AsJson,

    [ValidateRange(1, 600)]
    [int] $TimeoutSec = 15
)

$ErrorActionPreference = 'Stop'

$scheme = if ($UseHttps) { 'https' } else { 'http' }
if (-not $Port) { $Port = [int]("5{0}{1}" -f $InstanceNumber, $(if ($UseHttps) { '14' } else { '13' })) }

function Invoke-SapControl {
    param(
        [Parameter(Mandatory)] [string] $Computer,
        [Parameter(Mandatory)] [string] $Method,
        [string] $Params = ''
    )
    $body = '<?xml version="1.0" encoding="utf-8"?>' +
    '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"><SOAP-ENV:Body>' +
    "<ns1:$Method xmlns:ns1=`"urn:SAPControl`">$Params</ns1:$Method>" +
    '</SOAP-ENV:Body></SOAP-ENV:Envelope>'
    $request = @{
        Uri             = "$($scheme)://$($Computer):$($Port)/SAPControl"
        Method          = 'Post'
        Body            = $body
        ContentType     = 'text/xml; charset=utf-8'
        TimeoutSec      = $TimeoutSec
        UseBasicParsing = $true
    }
    if ($Credential) {
        $request.Credential = $Credential
        # PowerShell 7 refuses basic auth over plain HTTP unless explicitly allowed.
        if ($PSVersionTable.PSVersion.Major -ge 6 -and $scheme -eq 'http') { $request.AllowUnencryptedAuthentication = $true }
    }
    $response = Invoke-WebRequest @request
    [xml]$response.Content
}

function ConvertFrom-SapItem {
    # Turns <item><a>1</a><b>2</b></item> into a hashtable by element LocalName.
    # (Avoids the PowerShell XML adapter clash between a child <name> and XmlNode.Name.)
    param([Parameter(Mandatory)] [System.Xml.XmlNode] $Node)
    $h = [ordered]@{}
    foreach ($child in $Node.ChildNodes) {
        if ($child.NodeType -eq [System.Xml.XmlNodeType]::Element) { $h[$child.LocalName] = $child.InnerText }
    }
    $h
}

function Get-SapItem {
    param([Parameter(Mandatory)] [xml] $Xml)
    foreach ($n in $Xml.GetElementsByTagName('item')) { ConvertFrom-SapItem -Node $n }
}

# Process colour -> severity name. Severities are collected in a list and the exit
# code is derived at the end with literal 'exit N' statements (same pattern as
# Test-SapPreflight.ps1); 'exit $variable' after changing the variable inside
# try/catch failed in PowerShell 7 with "Argument types do not match".
$severityMap = @{ 'SAPControl-GREEN' = 'OK'; 'SAPControl-YELLOW' = 'WARNING'; 'SAPControl-RED' = 'CRITICAL'; 'SAPControl-GRAY' = 'CRITICAL' }
$severities = New-Object System.Collections.Generic.List[string]
$rows = New-Object System.Collections.Generic.List[object]
$wpRows = New-Object System.Collections.Generic.List[object]

foreach ($c in $ComputerName) {
    try {
        $xml = Invoke-SapControl -Computer $c -Method 'GetProcessList'
        foreach ($p in (Get-SapItem -Xml $xml)) {
            $colour = [string]$p['dispstatus']
            if ($severityMap.ContainsKey($colour)) { $severities.Add($severityMap[$colour]) }
            else { $severities.Add('CRITICAL') }
            # Build the object first: inside a method call like .Add(...) PowerShell would
            # treat the comma of "-replace 'a', 'b'" as an argument separator.
            $status = ([string]$p['dispstatus']).Replace('SAPControl-', '')
            $row = [pscustomobject]@{
                Host      = $c
                Port      = $Port
                Process   = $p['name']
                Status    = $status
                Text      = $p['textstatus']
                Started   = $p['starttime']
                ProcessId = $p['pid']
            }
            $rows.Add($row)
        }
    }
    catch {
        $severities.Add('CRITICAL')
        Write-Warning ("{0}: sapstartsrv not reachable on port {1} - {2}" -f $c, $Port, $_.Exception.Message)
        $row = [pscustomobject]@{
            Host = $c; Port = $Port; Process = '-'; Status = 'UNREACHABLE'
            Text = $_.Exception.Message; Started = ''; ProcessId = ''
        }
        $rows.Add($row)
    }

    if ($WorkProcesses) {
        try {
            $xml = Invoke-SapControl -Computer $c -Method 'ABAPGetWPTable' -Params '<activeOnly>false</activeOnly>'
            foreach ($w in (Get-SapItem -Xml $xml)) {
                $wpRow = [pscustomobject]@{
                    Host = $c; No = $w['No']; Type = $w['Typ']; Status = $w['Status']; Reason = $w['Reason']
                    Errors = $w['Err']; TimeSec = $w['Time']; Program = $w['Program']; Client = $w['Client']
                    User = $w['User']; Action = $w['Action']; Table = $w['Table']
                }
                $wpRows.Add($wpRow)
            }
        }
        catch {
            Write-Warning ("{0}: ABAPGetWPTable failed (protected method? use -Credential <sid>adm) - {1}" -f $c, $_.Exception.Message)
        }
    }
}

if ($AsJson) {
    # Plain arrays via ToArray(): wrapping a generic List in @() inside a hashtable
    # literal can fail in PowerShell 7 with "Argument types do not match".
    [object[]] $processArray = $rows.ToArray()
    [object[]] $wpArray = $wpRows.ToArray()
    $result = New-Object -TypeName psobject
    $result | Add-Member -MemberType NoteProperty -Name Processes -Value $processArray
    $result | Add-Member -MemberType NoteProperty -Name WorkProcesses -Value $wpArray
    ConvertTo-Json -InputObject $result -Depth 4 | Write-Output
}
else {
    $rows | Format-Table -AutoSize | Out-String -Width 200 | Write-Output
    if ($WorkProcesses) { $wpRows | Format-Table -AutoSize | Out-String -Width 250 | Write-Output }
}
if ($severities.Contains('CRITICAL')) { exit 2 }
if ($severities.Contains('WARNING')) { exit 1 }
exit 0
