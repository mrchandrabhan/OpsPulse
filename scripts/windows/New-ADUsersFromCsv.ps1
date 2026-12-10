<#
.SYNOPSIS
    Bulk-onboard Active Directory users from a CSV file.
.DESCRIPTION
    Creates AD accounts in the right OU, adds them to department groups, sets a temporary
    password that must be changed at first logon, and writes an audit log. Supports -WhatIf.
    CSV columns: FirstName,LastName,Department,Title,Manager
.EXAMPLE
    .\New-ADUsersFromCsv.ps1 -CsvPath .\new_hires.csv -Domain corp.local -WhatIf
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][ValidateScript({ Test-Path $_ })][string]$CsvPath,
    [Parameter(Mandatory)][string]$Domain,
    [string]$BaseOU = "OU=Staff",
    [string]$LogPath = ".\ad-onboarding-$(Get-Date -Format yyyyMMdd-HHmmss).log"
)

Import-Module ActiveDirectory -ErrorAction Stop
$domainDN = ($Domain.Split('.') | ForEach-Object { "DC=$_" }) -join ','

function Write-Log([string]$Message, [string]$Level = 'INFO') {
    $line = "{0} [{1}] {2}" -f (Get-Date -Format s), $Level, $Message
    Add-Content -Path $LogPath -Value $line
    Write-Host $line
}

function New-TempPassword {
    $chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789!@#$%'
    -join (1..16 | ForEach-Object { $chars[(Get-Random -Maximum $chars.Length)] })
}

foreach ($row in Import-Csv -Path $CsvPath) {
    $sam = ("{0}{1}" -f $row.FirstName.Substring(0, 1), $row.LastName).ToLower() -replace '[^a-z0-9]', ''
    $ou  = "OU=$($row.Department),$BaseOU,$domainDN"

    if (Get-ADUser -Filter "SamAccountName -eq '$sam'" -ErrorAction SilentlyContinue) {
        Write-Log "User $sam already exists - skipped" 'WARN'
        continue
    }

    $params = @{
        Name                  = "$($row.FirstName) $($row.LastName)"
        GivenName             = $row.FirstName
        Surname               = $row.LastName
        SamAccountName        = $sam
        UserPrincipalName     = "$sam@$Domain"
        Department            = $row.Department
        Title                 = $row.Title
        Path                  = $ou
        AccountPassword       = (ConvertTo-SecureString (New-TempPassword) -AsPlainText -Force)
        ChangePasswordAtLogon = $true
        Enabled               = $true
    }
    if ($row.Manager) { $params.Manager = $row.Manager }

    if ($PSCmdlet.ShouldProcess($sam, "Create AD user in $ou")) {
        try {
            New-ADUser @params -ErrorAction Stop
            Add-ADGroupMember -Identity "GRP-$($row.Department)" -Members $sam -ErrorAction Stop
            Write-Log "Created $sam in $ou and added to GRP-$($row.Department)"
        }
        catch {
            Write-Log "Failed to create ${sam}: $($_.Exception.Message)" 'ERROR'
        }
    }
}
Write-Log "Onboarding run complete. Log: $LogPath"
