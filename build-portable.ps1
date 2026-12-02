# Builds the portable copy: dist\Androidbox-Portable-<version>.zip. Unzip it anywhere and run Androidbox.exe, no
# install. The portable.txt beside the exe keeps every file (SDK, instances, settings) in AndroidboxData next to it
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$version = (Select-String -Path androidbox\__init__.py -Pattern 'VERSION = "(.+)"').Matches[0].Groups[1].Value

if (-not (Test-Path .venv)) {
    python -m venv .venv
}
.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller

foreach ($folder in "build\Androidbox", "dist\Androidbox") {
    if (Test-Path $folder) {
        attrib -R $folder /S /D
        Remove-Item -Recurse -Force $folder
    }
}

# A version resource keeps antivirus heuristics from flagging the unsigned exe, as in build.ps1
$parts = @(($version -split '\.') + @("0", "0", "0", "0"))[0..3]
$fileVers = $parts -join ", "
New-Item -ItemType Directory -Force -Path "$PSScriptRoot\build" | Out-Null
Set-Content -Path "$PSScriptRoot\build\version_info.txt" -Encoding utf8 -Value @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($fileVers), prodvers=($fileVers), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable(u'040904B0', [
      StringStruct(u'CompanyName', u'Wolklaw'),
      StringStruct(u'FileDescription', u'Androidbox'),
      StringStruct(u'FileVersion', u'$version.0'),
      StringStruct(u'InternalName', u'Androidbox'),
      StringStruct(u'LegalCopyright', u'Wolklaw'),
      StringStruct(u'OriginalFilename', u'Androidbox.exe'),
      StringStruct(u'ProductName', u'Androidbox'),
      StringStruct(u'ProductVersion', u'$version.0')])]),
    VarFileInfo([VarStruct(u'Translation', [1033, 1200])])
  ]
)
"@

.venv\Scripts\pyinstaller.exe "$PSScriptRoot\Androidbox.pyw" `
    --name Androidbox `
    --onedir `
    --windowed `
    --noupx `
    --icon "$PSScriptRoot\assets\androidbox.ico" `
    --add-data "$PSScriptRoot\assets\androidbox.ico;assets" `
    --add-data "$PSScriptRoot\locales;locales" `
    --version-file "$PSScriptRoot\build\version_info.txt" `
    --exclude-module tkinter `
    --collect-all sdl2dll `
    --distpath "$PSScriptRoot\dist" `
    --workpath "$PSScriptRoot\build" `
    --specpath "$PSScriptRoot\build" `
    --noconfirm `
    --clean `
    --log-level WARN
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed"
}

Set-Content -Path "dist\Androidbox\portable.txt" -Encoding utf8 -Value @"
This copy of Androidbox is portable. It keeps everything in the AndroidboxData folder beside Androidbox.exe and
nothing in your user folder. Delete this file to make it use %LOCALAPPDATA%\Androidbox like the installed app.
"@
Set-Content -Path "dist\Androidbox\README.txt" -Encoding utf8 -Value @"
Androidbox $version (portable)

Run Androidbox.exe. Nothing to install. The first start downloads the Android SDK (a few GB) into AndroidboxData.
Keep the folder somewhere with room, such as D:\Androidbox, rather than Program Files.

Androidbox $version 便携版：直接双击 Androidbox.exe，免安装。首次启动会下载安卓 SDK（几个 GB）到旁边的
AndroidboxData 文件夹，请放在空间够的盘，不要放 Program Files。
"@

$zip = "dist\Androidbox-Portable-$version.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "dist\Androidbox" -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Built $zip"
