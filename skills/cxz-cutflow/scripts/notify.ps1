param([string]$Title,[string]$Body)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$tray = [System.Windows.Forms.NotifyIcon]::new()
try {
    $tray.Icon=[System.Drawing.SystemIcons]::Information
    $tray.Visible=$true
    $tray.ShowBalloonTip(9000,$Title,$Body,[System.Windows.Forms.ToolTipIcon]::Info)
    Start-Sleep -Seconds 11
} finally {
    $tray.Visible=$false
    $tray.Dispose()
}
