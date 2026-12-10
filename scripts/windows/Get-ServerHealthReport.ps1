<#
.SYNOPSIS
    Collects health data (uptime, disk, services, pending reboot, recent errors) from Windows servers
    and exports an HTML report. Runs remotely over WinRM.
.EXAMPLE
    .\Get-ServerHealthReport.ps1 -ComputerName dc-01,file-01 -OutFile .\health.html
#>
[CmdletBinding()]
param(
    [string[]]$ComputerName = @($env:COMPUTERNAME),
    [string[]]$CriticalServices = @('W32Time', 'Dnscache', 'LanmanServer', 'WinRM'),
    [string]$OutFile = ".\server-health-$(Get-Date -Format yyyyMMdd).html"
)

$results = Invoke-Command -ComputerName $ComputerName -ArgumentList (,$CriticalServices) -ScriptBlock {
    param($services)
    $os = Get-CimInstance Win32_OperatingSystem
    $disk = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" |
        ForEach-Object { "{0} {1:N0}% free" -f $_.DeviceID, ($_.FreeSpace / $_.Size * 100) }
    $stopped = Get-Service -Name $services -ErrorAction SilentlyContinue | Where-Object Status -ne 'Running'
    $pendingReboot = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'
    $errors = (Get-WinEvent -FilterHashtable @{ LogName = 'System'; Level = 2; StartTime = (Get-Date).AddHours(-24) } -ErrorAction SilentlyContinue).Count
    [pscustomobject]@{
        Server          = $env:COMPUTERNAME
        OS              = $os.Caption
        UptimeDays      = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalDays, 1)
        MemoryFreePct   = [math]::Round($os.FreePhysicalMemory / $os.TotalVisibleMemorySize * 100, 1)
        Disks           = $disk -join '; '
        StoppedServices = ($stopped.Name -join ', ')
        PendingReboot   = $pendingReboot
        SystemErrors24h = $errors
    }
}

$results | Select-Object * -ExcludeProperty PSComputerName, RunspaceId |
    ConvertTo-Html -Title "Server Health Report" -PreContent "<h2>Server Health - $(Get-Date)</h2>" |
    Out-File $OutFile
Write-Host "Report written to $OutFile"
