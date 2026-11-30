# Smoke test del instalador en modo «Solo cliente» y silencioso (/MODE=client), el que usará `checkpoint-client update`.
# Uso, desde la raíz del repositorio (tras build.ps1):  pwsh packaging/windows/smoke-client-installer.ps1
# Instala dos veces (la segunda, encima, como una actualización) y comprueba: código de salida 0 sin ventanas, que
# checkpoint-client.exe queda instalado y responde a `version`, que no se instala el hub ni se arranca, que la carpeta
# de configuración del cliente no se toca (un fichero centinela se conserva) y que no se crea ninguna Tarea Programada.
# No lanza nada que necesite el hub: no vincula. Desinstala al acabar.
# NO cubre: la reinstalación sobre un cliente realmente vinculado (Credential Manager) ni el arranque al iniciar sesión.
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$version = (Get-Content (Join-Path $root VERSION) -Raw).Trim()
$exe = Join-Path $root "packaging\windows\Output\Checkpoint-Setup-$version.exe"
if (-not (Test-Path $exe)) { throw "No existe ${exe}: ejecuta antes build.ps1" }
$base = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { $env:TEMP }
$dir = Join-Path $base "checkpoint-client-installer-smoke"
# Configuración del cliente en Windows: %USERPROFILE%\.config\checkpoint-client (la misma que usa el desinstalador).
$cfg = Join-Path $env:USERPROFILE ".config\checkpoint-client"
$sentinel = Join-Path $cfg "smoke-sentinel.txt"
$sentinelText = "no tocar $([guid]::NewGuid())"

function Install-Client {
  $p = Start-Process $exe -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MODE=client", "/DIR=`"$dir`"", "/LOG=`"$dir.log`"" -PassThru
  if (-not $p.WaitForExit(180000)) { $p.Kill(); throw "El instalador no terminó en 180 s (¿ventana bloqueante?)" }
  if ($p.ExitCode -ne 0) { if (Test-Path "$dir.log") { Get-Content "$dir.log" -Tail 40 }; throw "El instalador salió con código $($p.ExitCode)" }
}

try {
  New-Item -ItemType Directory -Path $cfg -Force | Out-Null
  Set-Content -Path $sentinel -Value $sentinelText -NoNewline
  foreach ($pass in 1, 2) {
    Install-Client
    $client = Join-Path $dir "checkpoint-client.exe"
    if (-not (Test-Path $client)) { throw "Pasada ${pass}: no quedó instalado $client" }
    if (Test-Path (Join-Path $dir "checkpoint.exe")) { throw "Pasada ${pass}: el modo cliente instaló el hub" }
    if (Get-Process checkpoint -ErrorAction SilentlyContinue) { throw "Pasada ${pass}: el modo cliente arrancó el hub" }
    $out = (& $client version) 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "Pasada ${pass}: version salió con código $LASTEXITCODE" }
    if ($out.Trim() -notmatch '^\d+\.\d+\.\d+') { throw "Pasada ${pass}: version no devolvió un número de versión: $out" }
    # La configuración no debe tocarse: el centinela sigue igual (conservado, no reescrito).
    if (-not (Test-Path $sentinel) -or (Get-Content $sentinel -Raw) -ne $sentinelText) { throw "Pasada ${pass}: la instalación tocó la configuración del cliente" }
    if (Get-ScheduledTask -TaskName "Checkpoint*" -ErrorAction SilentlyContinue) { throw "Pasada ${pass}: se registró una Tarea Programada" }
    Write-Host "OK pasada ${pass}: cliente $($out.Trim()) instalado en silencio, sin hub, configuración intacta"
  }
}
catch {
  if (Test-Path "$dir.log") { Write-Host "--- log del instalador (cola) ---"; Get-Content "$dir.log" -Tail 40 }
  throw
}
finally {
  $unins = Join-Path $dir "unins000.exe"
  if (Test-Path $unins) {
    $u = Start-Process $unins -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -PassThru
    $u.WaitForExit()
    for ($i = 0; $i -lt 30 -and (Test-Path $unins); $i++) { Start-Sleep -Seconds 1 }
    if (Test-Path $unins) { Write-Warning "La desinstalación no terminó en 30 s" }
  }
  Remove-Item $sentinel -Force -ErrorAction SilentlyContinue
}
