#pragma once
#include <string>
inline const std::string COLLECT=R"PS(# Read-only allowlisted Windows inventory. No startup commands or device serials are emitted.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$env:PSModulePath=$PSHOME+'\Modules'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding

function Collect-Section([scriptblock]$Action) {
    $data = @()
    try {
        $data = @(& $Action | Select-Object -First 100001)
        if ($data.Count -gt 100000) {return @{status='unavailable'; rows=@(); reason='row limit'}}
        return @{status='ok'; rows=$data}
    } catch {
        # No raw errors: exception messages can contain personal file paths.
        return @{status='unavailable'; rows=@(); reason='query unavailable'}
    }
}
function Hash-Text([string]$InputText) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($InputText)))).Replace('-','').ToLowerInvariant() }
    finally {$sha.Dispose()}
}
function Date-Text($Value) {
    if ($null -eq $Value) { return '' }
    if ($Value -is [DateTime]) { return $Value.ToString('yyyy-MM-dd') }
    return [string]$Value
}

$result = [ordered]@{}
$result.os = Collect-Section {
    $os = CimCmdlets\Get-CimInstance -ClassName Win32_OperatingSystem -Property Caption,Version,BuildNumber -ErrorAction Stop
    [pscustomobject]@{id='windows'; name=$os.Caption; version=$os.Version; build=$os.BuildNumber}
}
$result.software = Collect-Section {
    $roots = @(
        @{path='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'; scope='machine-x64'},
        @{path='HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'; scope='machine-x86'},
        @{path='HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'; scope='current-user'}
    )
    foreach ($r in $roots) {
        if (-not (Test-Path -LiteralPath $r.path)) {continue}
        foreach ($k in Get-ChildItem -LiteralPath $r.path) {
            $display = $k.GetValue('DisplayName',$null,[Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
            if ($display -is [string] -and $display) {
                [pscustomobject]@{
                    id=(Hash-Text ($r.scope+'|'+$k.PSChildName)); name=$display; version=[string]($k.GetValue('DisplayVersion',$null,[Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames));
                    publisher=[string]($k.GetValue('Publisher',$null,[Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)); installed=(Date-Text ($k.GetValue('InstallDate',$null,[Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames))); scope=$r.scope
                }
            }
        }
    }
}
$result.drivers = Collect-Section {
    CimCmdlets\Get-CimInstance -ClassName Win32_PnPSignedDriver -Property DeviceID,DeviceName,DriverVersion,DriverProviderName,IsSigned,DriverDate -ErrorAction Stop | ForEach-Object {
        if ($_.DeviceID) {
            [pscustomobject]@{id=(Hash-Text $_.DeviceID); name=[string]$_.DeviceName; version=[string]$_.DriverVersion;
                provider=[string]$_.DriverProviderName; signed=[bool]$_.IsSigned; date=(Date-Text $_.DriverDate)}
        }
    }
}
$result.updates = Collect-Section {
    Microsoft.PowerShell.Management\Get-HotFix -ErrorAction Stop | ForEach-Object {
        if ($_.HotFixID) {
            [pscustomobject]@{id=[string]$_.HotFixID; name=[string]$_.HotFixID; category=[string]$_.Description; installed=(Date-Text $_.InstalledOn)}
        }
    }
}
$result.startup = Collect-Section {
    # Never read or save registry Run values (commands can contain tokens).
    $roots = @(
        @{path='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run'; scope='machine-run'},
        @{path='HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run'; scope='machine-run-x86'},
        @{path='HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run'; scope='current-user-run'},
        @{path='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce'; scope='machine-run-once'},
        @{path='HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce'; scope='current-user-run-once'}
    )
    foreach ($r in $roots) {
        if (-not (Test-Path -LiteralPath $r.path)) {continue}
        $key = Get-Item -LiteralPath $r.path
        foreach ($n in $key.GetValueNames()) {
            [pscustomobject]@{id=(Hash-Text ($r.scope+'|'+$n)); name=[string]$n; scope=$r.scope}
        }
    }
    foreach ($r in @(
        @{path=[Environment]::GetFolderPath('Startup'); scope='current-user-folder'},
        @{path=[Environment]::GetFolderPath('CommonStartup'); scope='all-users-folder'}
    )) {
        if (-not $r.path) {continue}
        if ($r.path -notmatch '^[A-Za-z]:\\' -or ([IO.DriveInfo]::new($r.path.Substring(0,3))).DriveType -eq [IO.DriveType]::Network) {throw 'non-local startup folder'}
        if (-not (Test-Path -LiteralPath $r.path)) {continue}
        $cursor = [IO.DirectoryInfo]::new($r.path)
        while ($null -ne $cursor) { if ($cursor.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'linked startup folder'}; $cursor=$cursor.Parent }
        Get-ChildItem -LiteralPath $r.path -File -Force | ForEach-Object {
            [pscustomobject]@{id=(Hash-Text ($r.scope+'|'+$_.Name)); name=$_.Name; scope=$r.scope; modified_utc=$_.LastWriteTimeUtc.ToString('o')}
        }
    }
}
$result.settings = Collect-Section {
    # Explicit non-secret numerical settings only; unset keys differ from configured values.
    $allow = @(
        @{id='explorer.hidden'; name='Explorer hidden files'; path='HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; value='Hidden'},
        @{id='explorer.extensions'; name='Explorer file extensions'; path='HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; value='HideFileExt'},
        @{id='explorer.superhidden'; name='Explorer protected files'; path='HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; value='ShowSuperHidden'},
        @{id='power.hibernate'; name='Hibernation enabled'; path='HKLM:\SYSTEM\CurrentControlSet\Control\Power'; value='HibernateEnabled'},
        @{id='power.faststartup'; name='Fast startup'; path='HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'; value='HiberbootEnabled'},
        @{id='update.pausepolicy'; name='Windows Update automatic update policy'; path='HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU'; value='NoAutoUpdate'},
        @{id='system.uac'; name='UAC enabled'; path='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'; value='EnableLUA'},
        @{id='game.dvr'; name='Game DVR enabled'; path='HKCU:\System\GameConfigStore'; value='GameDVR_Enabled'}
    )
    foreach ($r in $allow) {
        $v = $null
        if (Test-Path -LiteralPath $r.path) {
            $key=Get-Item -LiteralPath $r.path
            if ($key.GetValueNames() -contains $r.value) {
                $raw = $key.GetValue($r.value,$null,[Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                if ($raw -is [int] -or $raw -is [long]) { $v = [long]$raw } else { $v = 'non-numeric' }
            }
        }
        [pscustomobject]@{id=$r.id; name=$r.name; value=$v}
    }
}
$result | ConvertTo-Json -Depth 7 -Compress
)PS";
