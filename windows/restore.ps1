# Start menu item "Restore a Rebuilt backup": replaces the data on this PC with a backup made in the app.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$root = Split-Path $PSScriptRoot
$python = "$root\python\python.exe"
$env:REBUILT_DATA = Join-Path $env:LOCALAPPDATA 'Rebuilt'
$log = Join-Path $env:REBUILT_DATA 'logs\restore.log'
function Show-Message($text, $buttons = 'OK', $icon = 'Information') {
    [System.Windows.Forms.MessageBox]::Show($text, 'Rebuilt', $buttons, $icon)
}
function Invoke-Backup([string]$arguments) {
    $run = Start-Process $python "-m app.backup $arguments" -WorkingDirectory "$root\api" -WindowStyle Hidden -Wait -PassThru `
        -RedirectStandardOutput "$log.out" -RedirectStandardError $log
    $run.ExitCode -eq 0
}

# The same lock as launch.ps1: the app cannot run, or be started, while data is being replaced.
$mutex = New-Object Threading.Mutex($false, 'Local\Rebuilt-47801')
try { $owner = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owner = $true }
if (-not $owner) { Show-Message 'Close Rebuilt first, wait a few seconds, then try again.' | Out-Null; exit 1 }
try {
    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    $pick = New-Object System.Windows.Forms.OpenFileDialog
    $pick.Title = 'Choose a Rebuilt backup'
    $pick.Filter = 'Rebuilt backup (*.zip)|*.zip'
    $folder = Join-Path $env:REBUILT_DATA 'backups'
    if (Test-Path $folder) { $pick.InitialDirectory = $folder }
    if ($pick.ShowDialog() -ne 'OK') { exit }
    $sure = Show-Message "Replace all Rebuilt data on this PC with this backup?`n`n$($pick.FileName)`n`nThe current data is backed up first." 'YesNo' 'Warning'
    if ($sure -ne 'Yes') { exit }
    # Copied first: making a new backup removes ones older than 14 days, which could be the chosen file.
    $copy = Join-Path $env:TEMP "rebuilt-restore-$PID.zip"
    Copy-Item $pick.FileName $copy
    if (-not (Invoke-Backup '')) {
        $sure = Show-Message 'The current data could not be backed up. Restore anyway? The current data will be lost.' 'YesNo' 'Warning'
        if ($sure -ne 'Yes') { exit }
    }
    if (Invoke-Backup "restore `"$copy`"") { Show-Message 'The backup is restored. You can open Rebuilt now.' | Out-Null }
    else { Show-Message "The backup could not be restored. Details are in $log" 'OK' 'Error' | Out-Null }
}
catch { Show-Message "$_" 'OK' 'Error' | Out-Null }
finally {
    if ($copy) { Remove-Item $copy -ErrorAction SilentlyContinue }
    $mutex.ReleaseMutex()
}
