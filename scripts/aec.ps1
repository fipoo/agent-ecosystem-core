$ErrorActionPreference = 'Stop'
$cli = Join-Path $PSScriptRoot 'aec'
$python = Get-Command py -ErrorAction SilentlyContinue
if ($python) {
    & py -3 $cli @args
} else {
    & python $cli @args
}
exit $LASTEXITCODE
