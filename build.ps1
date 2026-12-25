param([string]$Python=".venv\Scripts\python.exe")
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
& $Python prepare.py
if ($LASTEXITCODE) {throw 'Build inputs failed validation'}
& $Python update_test.py
if ($LASTEXITCODE) {throw 'Update test failed'}
& "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /out:ApplyUpdate.exe ApplyUpdate.cs
if ($LASTEXITCODE) {throw 'Update helper compilation failed'}
& $Python -m PyInstaller --noconfirm --onefile --windowed --name Polka --add-binary "ApplyUpdate.exe;." --icon polka.ico --add-data "words.json;." --add-data "translate-en_ru-1_9;translate-en_ru-1_9" --add-data "Dictionary-license.txt;." --collect-binaries ctranslate2 --exclude-module torch --exclude-module tensorflow --exclude-module transformers --exclude-module scipy --exclude-module pandas --exclude-module matplotlib --exclude-module onnx --exclude-module pymupdf --add-binary "rclone.exe;." --add-data "RCLONE-LICENSE.txt;." --add-data "arrow.svg;." --add-data "check.svg;." --add-data "polka.ico;." --collect-all pypdfium2_raw --collect-submodules winrt --add-data "model;model" --collect-binaries onnxruntime --exclude-module PySide6.QtNetwork --distpath dist app.py *> build.log
if ($LASTEXITCODE) {Get-Content build.log -Tail 15;throw 'Build failed'}
$test=New-Item -ItemType Directory -Path (Join-Path 'build' ([guid]::NewGuid().ToString()))
$p=Start-Process -FilePath (Resolve-Path dist/Polka.exe) -WorkingDirectory $test.FullName -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
if ($p.ExitCode -ne 0 -or (Get-Content (Join-Path $test.FullName 'check.log') -Raw).Trim() -ne 'OK'){throw 'Self-test failed'}
Write-Output 'OK'
