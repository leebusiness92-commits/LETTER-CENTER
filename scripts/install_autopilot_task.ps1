# Registers the hourly "Letter Center Autopilot" task for the current user.
# It runs `lc autopilot tick`, which does nothing unless the autopilot is switched on in the app,
# and only works while you're logged in and the PC is awake.
# Run:     powershell -ExecutionPolicy Bypass -File scripts\install_autopilot_task.ps1
# Remove:  Unregister-ScheduledTask -TaskName 'Letter Center Autopilot' -Confirm:$false
param([string]$Repo = (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)))
$pythonw = Join-Path $Repo '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "No virtual environment at $pythonw" }

$action   = New-ScheduledTaskAction -Execute $pythonw -Argument '-m lettercenter.cli autopilot tick' -WorkingDirectory $Repo
$trigger  = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddHours((Get-Date).Hour + 1) -RepetitionInterval (New-TimeSpan -Hours 1)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName 'Letter Center Autopilot' -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Letter Center: drafts, checks, publishes and sends the newsletter when due (only if autopilot is on).' -Force | Out-Null
"Registered 'Letter Center Autopilot' (hourly)."
