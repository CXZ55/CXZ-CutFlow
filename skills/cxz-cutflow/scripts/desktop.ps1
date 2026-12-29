param([string[]]$Desktop = @([Environment]::GetFolderPath('DesktopDirectory'),[Environment]::GetFolderPath('CommonDesktopDirectory')), [string]$Title='')
$ErrorActionPreference='Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$shell = New-Object -ComObject WScript.Shell
$rows = foreach ($dir in ($Desktop | Select-Object -Unique)) {
    if (-not $dir -or -not (Test-Path -LiteralPath $dir -PathType Container)) {continue}
    foreach ($item in (Get-ChildItem -LiteralPath $dir -Filter '*.lnk' -File)) {
        try {
            $target = $shell.CreateShortcut($item.FullName).TargetPath
            if (-not $target -or $target -match '(?i)\.(exe|bat|cmd|vbs|url|msc|cpl|ps1|dll)$') {continue}
            if ($Title -and -not ($item.BaseName.Contains($Title) -or $target.Contains($Title))) {continue}
            if ($target -notmatch '^(?:[a-zA-Z]:\\|\\\\)' -or -not (Test-Path -LiteralPath $target -PathType Container)) {continue}
            if (-not (Split-Path -Path $target -Leaf)) {continue}
            $names = @(Get-ChildItem -LiteralPath $target -Name -ErrorAction Stop)
            $keys = @($names | Where-Object {$_ -match '(?i)剪辑名单|剧本|^素材$|^导出$|^输出$|PR.*工程|合[板版]|XML|\.prproj$|\.pdf$|^分集'})
            if ($keys.Count -or $Title) {
                [pscustomobject]@{shortcut=$item.Name;target=$target; clues=$keys; local=[bool]($names -match '剪辑名单|PR.*工程'); server=[bool]($names -match '合[板版]|xml')}
            }
        } catch {
            if ($Title) {[pscustomobject]@{shortcut=$item.Name;error=$_.Exception.Message}}
        }
    }
}
ConvertTo-Json -InputObject @($rows) -Depth 4
