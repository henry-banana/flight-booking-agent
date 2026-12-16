[CmdletBinding()]
param(
    [string]$TempRoot = $(if (Test-Path -LiteralPath 'D:\Cache\Temp' -PathType Container) {
        'D:\Cache\Temp'
    } else {
        [System.IO.Path]::GetTempPath()
    })
)

$ErrorActionPreference = 'Stop'

function Invoke-Uv {
    & uv @args
    if ($LASTEXITCODE -ne 0) {
        throw "uv exited with code $LASTEXITCODE."
    }
}

$resolvedTemp = (Resolve-Path -LiteralPath $TempRoot).Path
$stage = Join-Path $resolvedTemp ('flight-agent-build-' + [guid]::NewGuid().ToString('N'))
$constraints = Join-Path $stage 'constraints.txt'
$wheel = $null
New-Item -ItemType Directory -Path $stage | Out-Null
Push-Location -LiteralPath $PSScriptRoot
try {
    Invoke-Uv export --locked --all-extras --no-dev --no-emit-project --no-hashes --quiet --output-file $constraints
    Invoke-Uv build --wheel --out-dir $stage
    $wheel = Get-ChildItem -LiteralPath $stage -File -Filter 'flight_agent-*.whl'
    if (@($wheel).Count -ne 1) {
        throw 'Expected one flight-agent wheel.'
    }
    $dist = Join-Path $PSScriptRoot 'dist'
    New-Item -ItemType Directory -Path $dist -Force | Out-Null
    $installedWheel = Join-Path $dist $wheel.Name
    Copy-Item -LiteralPath $wheel.FullName -Destination $installedWheel
    $uri = ([uri]$installedWheel).AbsoluteUri
    Invoke-Uv tool install --python 3.12 --force --reinstall-package flight-agent --link-mode=copy --constraints $constraints "flight-agent[scratch,framework,evaluation] @ $uri"
    if (Get-Command flight-agent -ErrorAction SilentlyContinue) {
        Write-Host 'Ready. Run flight-agent.'
    } else {
        Write-Host 'Run uv tool update-shell and reopen your terminal, then run flight-agent.'
    }
} finally {
    Pop-Location
    if ($wheel) {
        Get-ChildItem -LiteralPath $stage -File -Filter 'flight_agent-*.whl' |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName }
    }
    foreach ($name in @('constraints.txt', '.gitignore')) {
        $file = Join-Path $stage $name
        if (Test-Path -LiteralPath $file -PathType Leaf) {
            Remove-Item -LiteralPath $file
        }
    }
    if (-not (Get-ChildItem -LiteralPath $stage -Force)) {
        Remove-Item -LiteralPath $stage
    }
}
