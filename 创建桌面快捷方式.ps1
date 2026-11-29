$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = [Environment]::GetFolderPath("Desktop")
$lnkPath = Join-Path $desktop "TriCouncil Desktop.lnk"
$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($lnkPath)
$shortcut.TargetPath = "wscript.exe"
$shortcut.Arguments = "`"$scriptDir\launch_silent.vbs`""
$shortcut.WorkingDirectory = $scriptDir
$shortcut.Description = "TriCouncil Desktop - Claude Code x Codex x Antigravity"
$shortcut.IconLocation = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe,0"
$shortcut.Save()
Write-Output "Created desktop shortcut: $lnkPath"
