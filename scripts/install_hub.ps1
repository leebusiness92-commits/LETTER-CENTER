# Sets up the Letter Center Hub (the phone version) for the current user:
#  1. a "Letter Center Hub" task that starts the hub at logon (and now), restarting it if it stops
#  2. `tailscale serve` so your own Tailscale devices reach it at https://<this-pc>.ts.net:8443
# Nothing is opened to the public internet.
# Run:     powershell -ExecutionPolicy Bypass -File scripts\install_hub.ps1
# Remove:  Unregister-ScheduledTask -TaskName 'Letter Center Hub' -Confirm:$false; tailscale serve --https=8443 off
param([string]$Repo = (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)), [int]$Port = 8765)
$pythonw = Join-Path $Repo '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "No virtual environment at $pythonw" }
$tailscale = (Get-Command tailscale -ErrorAction SilentlyContinue).Source
if (-not $tailscale) { $tailscale = 'C:\Program Files\Tailscale\tailscale.exe' }
if (-not (Test-Path $tailscale)) { throw "Tailscale isn't installed. Get it from https://tailscale.com/download" }

$action   = New-ScheduledTaskAction -Execute $pythonw -Argument "-m lettercenter.cli hub serve --port $Port" -WorkingDirectory $Repo
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Letter Center Hub' -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Letter Center Hub: the phone version, private to your Tailscale devices.' -Force | Out-Null
Start-ScheduledTask -TaskName 'Letter Center Hub'
"Registered and started 'Letter Center Hub' on 127.0.0.1:$Port."

& $tailscale serve --bg --https=8443 "http://127.0.0.1:$Port"
if ($LASTEXITCODE -ne 0) { throw "tailscale serve failed (exit $LASTEXITCODE)." }
$dns = ((& $tailscale status --json) | ConvertFrom-Json).Self.DNSName.TrimEnd('.')
"Phone address: https://${dns}:8443  (your Tailscale devices only)"
