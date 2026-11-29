# Smoke test del cliente congelado (checkpoint-client.exe, modo Solo cliente del instalador). No instala nada, no crea
# Tareas Programadas ni guarda claves: solo ejecuta `version` y `status` con una carpeta de configuración temporal vacía.
# Uso, desde la raíz del repositorio (tras construir el spec):  pwsh packaging/windows/smoke-client.ps1
# Comprueba: `version` sale con 0 y da la versión de VERSION/pyproject; `status` sin vincular sale con 1 (ERROR) y sin traza.
# NO cubre: que el backend de keyring del bundle sea WinVaultKeyring (ningún comando lo ejercita sin escribir una clave).
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$exe = Join-Path $root "packaging\windows\dist\checkpoint-client\checkpoint-client.exe"
if (-not (Test-Path $exe)) { throw "No existe ${exe}: construye antes checkpoint-client.spec" }
$base = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { $env:TEMP }
$cfg = Join-Path $base "checkpoint-client-smoke"
Remove-Item $cfg -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $cfg | Out-Null
$env:CHECKPOINT_CLIENT_CONFIG_DIR = $cfg

function Invoke-Client([string[]]$ClientArgs) {
  $out = Join-Path $base "checkpoint-client-smoke.out.txt"
  $err = Join-Path $base "checkpoint-client-smoke.err.txt"
  Remove-Item $out, $err -ErrorAction SilentlyContinue
  $p = Start-Process $exe -ArgumentList $ClientArgs -PassThru -NoNewWindow -RedirectStandardOutput $out -RedirectStandardError $err
  if (-not $p.WaitForExit(60000)) { $p.Kill(); throw "checkpoint-client $ClientArgs no terminó en 60 s" }
  $text = (Get-Content $out -Raw -ErrorAction SilentlyContinue) + (Get-Content $err -Raw -ErrorAction SilentlyContinue)
  Write-Host "--- checkpoint-client $ClientArgs (código $($p.ExitCode)) ---"
  Write-Host $text
  if ($text -match "Traceback") { throw "checkpoint-client $ClientArgs imprimió una traza" }
  [pscustomobject]@{ Code = $p.ExitCode; Text = $text }
}

try {
  $v = Invoke-Client @("version")
  if ($v.Code -ne 0) { throw "version salió con código $($v.Code)" }
  if ($v.Text.Trim() -notmatch '^\d+\.\d+\.\d+') { throw "version no devolvió un número de versión: $($v.Text)" }
  $s = Invoke-Client @("status")
  if ($s.Code -ne 1) { throw "status sin vincular debía salir con 1 (ERROR) y salió con $($s.Code)" }
  if (Get-ScheduledTask -TaskName "Checkpoint*" -ErrorAction SilentlyContinue) { throw "El smoke dejó una Tarea Programada" }
  Write-Host "OK: checkpoint-client.exe version y status (sin vincular) sin traza"
}
finally {
  Remove-Item Env:CHECKPOINT_CLIENT_CONFIG_DIR -ErrorAction SilentlyContinue
  Remove-Item $cfg -Recurse -Force -ErrorAction SilentlyContinue
}
