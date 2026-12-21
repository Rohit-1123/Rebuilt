# Adds "Rebuilt" to the desktop and Start menu. Run again if you move the project folder.
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
    $link = $shell.CreateShortcut((Join-Path $folder 'Rebuilt.lnk'))
    $link.TargetPath = 'powershell.exe'
    $link.Arguments = "-NoProfile -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File `"$PSScriptRoot\launch.ps1`""
    $link.WorkingDirectory = Split-Path $PSScriptRoot
    $link.IconLocation = "$PSScriptRoot\rebuilt.ico"
    $link.WindowStyle = 7
    $link.Description = 'Vehicle damage inspection'
    $link.Save()
    "Created $($link.FullName)"
}
