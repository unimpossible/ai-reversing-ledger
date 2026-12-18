# Run a command and keep its full output as citable evidence for a ledger record (Windows).
#   .\run_evidence.ps1 C-W016 -- powershell -File staging\win_pipe_scan.ps1
# Writes $env:LEDGER_DIR\evidence\<id>\<UTC-timestamp>_<cmd>.txt (default .\ledger) and prints path + sha256.
param([Parameter(Mandatory)][string]$Id, [Parameter(ValueFromRemainingArguments)][string[]]$Rest)
if (-not $Rest -or $Rest[0] -ne '--' -or $Rest.Count -lt 2) { Write-Error "usage: run_evidence.ps1 <record-id> -- <command> [args...]"; exit 2 }
$cmd = $Rest[1]; $cmdArgs = if ($Rest.Count -gt 2) { $Rest[2..($Rest.Count-1)] } else { @() }
$root = if ($env:LEDGER_DIR) { $env:LEDGER_DIR } else { 'ledger' }
$dir = Join-Path $root "evidence\$Id"; New-Item -ItemType Directory -Force -Path $dir | Out-Null
$ts = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$name = ([IO.Path]::GetFileName($cmd)) -replace '[^A-Za-z0-9._-]', '_'
$out = Join-Path $dir "${ts}_$name.txt"
@("# record: $Id", "# when:   $((Get-Date).ToUniversalTime().ToString('s'))Z", "# host:   $env:COMPUTERNAME",
  "# user:   $(whoami)", "# cmd:    $cmd $($cmdArgs -join ' ')", "# ----") | Set-Content -Encoding utf8 $out
& $cmd @cmdArgs 2>&1 | Tee-Object -FilePath $out -Append
$rc = $LASTEXITCODE
Add-Content -Encoding utf8 $out "# ---- exit: $rc"
Write-Host "`nevidence: $out"; Write-Host "sha256:   $((Get-FileHash -Algorithm SHA256 $out).Hash.ToLower())"
exit $rc
