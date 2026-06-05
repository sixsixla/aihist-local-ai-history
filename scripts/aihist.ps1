$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$Src = Join-Path $RepoRoot "src"
if ($env:PYTHONPATH) {
    $env:PYTHONPATH = "$Src;$env:PYTHONPATH"
} else {
    $env:PYTHONPATH = $Src
}
& py -m aihist @args
exit $LASTEXITCODE
