# Build standalone Zero-Docker Windows executable: CAFFEA-Bridge.exe
# Usage (from repository root):
#   powershell -ExecutionPolicy Bypass -File edge\build_windows_exe.ps1

$ErrorActionPreference = 'Stop'
Write-Host "=== CAFFEA Bridge — Compilation binaire Windows sans Docker ===" -ForegroundColor Yellow

python -m pip install --upgrade pip pyinstaller httpx numpy opencv-python-headless onnxruntime
python -m PyInstaller `
  --onefile `
  --name "CAFFEA-Bridge" `
  --collect-all onnxruntime `
  --hidden-import cv2 `
  edge\bridge.py

Write-Host ""
Write-Host "Succes ! Executable pret dans : dist\CAFFEA-Bridge.exe" -ForegroundColor Green
Write-Host "Le client n'a qu'a double-cliquer sur CAFFEA-Bridge.exe et entrer le code a 6 chiffres !" -ForegroundColor Cyan
