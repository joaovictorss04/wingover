<#
.SYNOPSIS
    Start Wingover in local mode: launches llama-server (only if none is running on the port), waits until it is
    ready, starts the app, and stops the server again when the app closes. Nothing is installed as a service.

.EXAMPLE
    .\scripts\start-local.ps1 -LlamaServer C:\tools\llama\llama-server.exe `
        -Model C:\models\Qwen3VL-8B-Instruct-Q4_K_M.gguf -MmProj C:\models\mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf

    The three paths can also come from WINGOVER_LLAMA_SERVER, WINGOVER_LLM_GGUF and WINGOVER_LLM_MMPROJ.
    The server listens on 127.0.0.1 only. Wingover's llama.cpp profile defaults to http://127.0.0.1:8080/v1.
#>
param(
    [string]$LlamaServer = $env:WINGOVER_LLAMA_SERVER,
    [string]$Model = $env:WINGOVER_LLM_GGUF,
    [string]$MmProj = $env:WINGOVER_LLM_MMPROJ,
    [int]$Port = 8080,
    [int]$Context = 16384,
    [int]$GpuLayers = 99,
    [switch]$NoVoice,
    [switch]$Minimized
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$base = "http://127.0.0.1:$Port"

function Test-LlamaServer {
    try { return (Invoke-RestMethod -Uri "$base/health" -TimeoutSec 2).status -eq 'ok' } catch { return $false }
}

$server = $null
if (Test-LlamaServer) {
    Write-Host "Using the local model server already running at $base"
} else {
    foreach ($name in 'LlamaServer', 'Model', 'MmProj') {
        $value = Get-Variable -Name $name -ValueOnly
        if (-not $value -or -not (Test-Path -LiteralPath $value)) {
            throw "Set -$name (or its WINGOVER_* environment variable) to an existing file."
        }
    }
    $q = { param($p) '"' + $p + '"' }
    $serverArgs = @(
        '--host', '127.0.0.1', '--port', $Port, '-m', (& $q $Model), '--mmproj', (& $q $MmProj),
        '-ngl', $GpuLayers, '-c', $Context, '-np', '1', '-b', '2048', '-ub', '2048', '-fa', 'on',
        '--jinja', '--no-webui', '-a', 'qwen3-vl-8b-instruct'
    )
    $log = Join-Path $env:TEMP 'wingover-llama-server.log'
    $server = Start-Process -FilePath $LlamaServer -ArgumentList $serverArgs -WindowStyle Hidden -PassThru `
        -RedirectStandardError $log
    Write-Host "Loading the local model (first time can take ~30 s; log: $log) ..."
    $deadline = (Get-Date).AddMinutes(3)
    while (-not (Test-LlamaServer)) {
        if ($server.HasExited) { throw "llama-server stopped while loading; see $log" }
        if ((Get-Date) -gt $deadline) { Stop-Process -Id $server.Id; throw "llama-server did not become ready; see $log" }
        Start-Sleep -Milliseconds 500
    }
    Write-Host "Local model ready at $base"
}

try {
    $appArgs = @()
    if ($NoVoice) { $appArgs += '--no-voice' }
    if ($Minimized) { $appArgs += '--minimized' }
    $exe = Join-Path $root '.venv\Scripts\wingover.exe'
    if (Test-Path -LiteralPath $exe) {
        & $exe @appArgs
    } else {
        Push-Location $root
        try { & uv run --no-sync wingover @appArgs } finally { Pop-Location }
    }
} finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id
        Write-Host 'Local model server stopped.'
    }
}
