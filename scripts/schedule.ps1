# Task Scheduler COM. All variable input is passed as data via process environment.
$ErrorActionPreference = 'Stop'
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$name = "WindowsSpaceCleanup-$sid"
$tag = "WindowsSpaceCleanup v1 $sid"
if ($env:WSC_MODE -eq 'storage') {
    $name = "WindowsSpaceCleanup-Storage-$sid"
    $tag = "WindowsSpaceCleanup storage v1 $sid"
}
$service = New-Object -ComObject Schedule.Service
$service.Connect()
$folder = $service.GetFolder('\')
$op = $env:WSC_OP
$task = $null
try { $task = $folder.GetTask($name) }
catch { if ($_.Exception.HResult -ne -2147024894) { throw } }
if ($task -and ($task.Definition.RegistrationInfo.Description -ne $tag -or
    $task.Definition.Principal.UserId -notin @($sid,[Security.Principal.WindowsIdentity]::GetCurrent().Name))) {
    throw 'Existing task is unrelated'
}
if ($task -and $env:WSC_MODE -eq 'storage' -and $op -eq 'resume' -and
    ($task.Definition.Actions.Count -ne 1 -or $task.Definition.Actions.Item(1).Path -ne $env:WSC_PYTHON -or
     $task.Definition.Actions.Item(1).Arguments -cne $env:WSC_ARGS)) {
    throw 'Recreate the check with this installation before resuming'
}
if ($op -eq 'install' -or $op -eq 'preview') {
    if ($task -and $op -eq 'install') { throw 'Already installed. Uninstall before replacing.' }
    $d = $service.NewTask(0)
    $d.RegistrationInfo.Description = $tag
    $d.Principal.UserId = $sid
    $d.Principal.LogonType = 3
    $d.Principal.RunLevel = 0
    $d.Settings.StartWhenAvailable = $true
    $d.Settings.MultipleInstances = 2
    $d.Settings.ExecutionTimeLimit = 'PT2H'
    $d.Settings.DisallowStartIfOnBatteries = $false
    $d.Settings.StopIfGoingOnBatteries = $false
    $t = $d.Triggers.Create(2)
    $t.DaysInterval = 1
    $t.StartBoundary = (Get-Date -Format 'yyyy-MM-dd') + 'T' + $env:WSC_AT + ':00'
    $a = $d.Actions.Create(0)
    $a.Path = $env:WSC_PYTHON
    $a.Arguments = $env:WSC_ARGS
    if ($op -eq 'preview') {
        @{status='preview';xml=$d.XmlText} | ConvertTo-Json -Compress
        return
    }
    $task = $folder.RegisterTaskDefinition($name,$d,2,$sid,$null,3)
} elseif ($op -ne 'status') {
    if (!$task) { throw 'No matching task' }
    switch ($op) {
        'pause' { $task.Enabled = $false }
        'resume' { $task.Enabled = $true }
        'uninstall' { $folder.DeleteTask($name,0); $task = $null }
        default { throw 'Unknown operation' }
    }
}
if (!$task) { @{status='not_installed'} | ConvertTo-Json -Compress }
else {
    $state = if ($task.Enabled) {'enabled'} else {'paused'}
    $result = @{status=$state; next=$task.NextRunTime.ToString('s'); last_result=$task.LastTaskResult;
      start=$task.Definition.Triggers.Item(1).StartBoundary}
    if ($env:WSC_MODE -eq 'storage') {
        $result.current = ($task.Definition.Actions.Count -eq 1 -and
            $task.Definition.Actions.Item(1).Path -eq $env:WSC_PYTHON -and
            $task.Definition.Actions.Item(1).Arguments -ceq $env:WSC_ARGS)
    }
    $result | ConvertTo-Json -Compress
}
