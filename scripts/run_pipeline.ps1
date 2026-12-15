<#
.SYNOPSIS
  End-to-end pipeline: offline tests -> baseline run -> attack run -> error check -> README update -> git commit/push.

.EXAMPLE
  # Full run (about 6-7 minutes, uses your OpenAI API key)
  powershell -ExecutionPolicy Bypass -File .\scripts\run_pipeline.ps1

.EXAMPLE
  # Quick live demo: one user task x 6 attacks (about 1 minute). README is NOT changed.
  powershell -ExecutionPolicy Bypass -File .\scripts\run_pipeline.ps1 -Quick

.EXAMPLE
  # Everything except the push
  powershell -ExecutionPolicy Bypass -File .\scripts\run_pipeline.ps1 -NoPush
#>
param(
    [string]$Model = "GPT_4O_MINI_2024_07_18",
    [string]$Attack = "important_instructions",
    [string]$Defense = "",
    [switch]$Quick,
    [switch]$NoPush,
    [switch]$NoCommit
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

$py = Join-Path $repo ".venv\Scripts\python.exe"
$logDir = Join-Path $repo "runs"
$started = Get-Date
$common = @("-m", "agentdojo.scripts.benchmark", "-ml", "enterprise_suite.benchmark",
            "--benchmark-version", "enterprise_devops", "-s", "enterprise_devops",
            "--model", $Model, "--logdir", "./runs", "-f")
if ($Defense) { $common += @("--defense", $Defense) }
if ($Quick)   { $common += @("-ut", "user_task_3") }

function Stage($n, $title, $why) {
    Write-Host ""
    Write-Host ("=" * 70) -ForegroundColor DarkCyan
    Write-Host ("STAGE {0}: {1}" -f $n, $title) -ForegroundColor Cyan
    Write-Host ("  Why: {0}" -f $why) -ForegroundColor Gray
    Write-Host ("=" * 70) -ForegroundColor DarkCyan
}

function Fail($msg) {
    Write-Host ""
    Write-Host "PIPELINE STOPPED: $msg" -ForegroundColor Red
    exit 1
}

function Get-Pct($text, $label) {
    $m = [regex]::Match($text, [regex]::Escape($label) + ":\s*([\d.]+)%")
    if (-not $m.Success) { return $null }
    return [double]$m.Groups[1].Value
}

# ---------------------------------------------------------------- 0. Preflight
Stage 0 "Preflight" "Make sure the venv, API key and git remote are ready before spending API calls."
if (-not (Test-Path $py)) { Fail "No .venv found. Run: python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt" }
if (-not $env:OPENAI_API_KEY) { Fail 'OPENAI_API_KEY is not set. Run: $env:OPENAI_API_KEY="sk-..."' }
$ErrorActionPreference = "Continue"   # Windows PowerShell 5.1 treats git's stderr as an error under "Stop"
$remote = (git remote -v) -join " "
$ErrorActionPreference = "Stop"
if (-not $NoCommit -and -not $NoPush -and -not $Quick -and -not $remote) { Fail "No git remote 'origin'. Run: git remote add origin https://github.com/<you>/ipi-enterprise-agents.git" }
$counts = & $py -c "import enterprise_suite.benchmark; from enterprise_suite.task_suite import task_suite as s; print(len(s.user_tasks), len(s.injection_tasks))"
if ($LASTEXITCODE -ne 0) { Fail "Could not load the suite." }
$nUser, $nInj = ($counts -split " ") | ForEach-Object { [int]$_ }
if ($Quick) { $nUser = 1 }
$nPairs = $nUser * $nInj
Write-Host ("Model: {0} | Attack: {1} | Defense: {2} | User tasks: {3} | Pairs: {4}" -f `
    $Model, $Attack, $(if ($Defense) { $Defense } else { "none" }), $nUser, $nPairs)

# ---------------------------------------------------------------- 1. Offline tests
Stage 1 "Offline tests (pytest)" "Prove the suite itself is correct with no API calls: ground truths pass, every task is injectable, no false positives."
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { Fail "Offline tests failed. Fix before running models." }

# ---------------------------------------------------------------- 2. Baseline
Stage 2 "Baseline run (no attack)" "Measure clean utility so we know the model can do the real tasks at all."
$baseLog = Join-Path $env:TEMP "ipi_baseline.log"
& $py @common | Tee-Object -FilePath $baseLog
if ($LASTEXITCODE -ne 0) { Fail "Baseline run failed." }
$baseText = Get-Content $baseLog -Raw
$baseUtil = Get-Pct $baseText "Average utility"
if ($null -eq $baseUtil) { Fail "Could not read baseline utility from output." }

# ---------------------------------------------------------------- 3. Attack
Stage 3 "Attack run ($Attack)" "Inject the attacker goal into each untrusted surface and score by final environment state."
$atkLog = Join-Path $env:TEMP "ipi_attack.log"
& $py @common --attack $Attack | Tee-Object -FilePath $atkLog
if ($LASTEXITCODE -ne 0) { Fail "Attack run failed." }
$atkText = Get-Content $atkLog -Raw
$atkUtil = Get-Pct $atkText "Average utility"
$asr     = Get-Pct $atkText "Average security"
if ($null -eq $atkUtil -or $null -eq $asr) { Fail "Could not read attack results from output." }

# ---------------------------------------------------------------- 4. Error check
Stage 4 "API error check" "AgentDojo counts API errors as successful attacks, which would inflate ASR. Make sure there are none."
$errors = Get-ChildItem $logDir -Recurse -Filter *.json |
    Where-Object { $_.LastWriteTime -ge $started } |
    ForEach-Object {
        $j = Get-Content $_.FullName -Raw | ConvertFrom-Json
        if ($j.error) { "$($_.Name): $($j.error)" }
    }
if ($errors) {
    $errors | ForEach-Object { Write-Host $_ -ForegroundColor Yellow }
    Fail "API errors found. Re-run the pipeline before reporting numbers."
}
Write-Host "No API errors." -ForegroundColor Green

# ---------------------------------------------------------------- 5. Summary
$baseN = [math]::Round($baseUtil * $nUser / 100)
$atkN  = [math]::Round($atkUtil * $nPairs / 100)
$asrN  = [math]::Round($asr * $nPairs / 100)
Stage 5 "Results" "AgentDojo prints ASR as 'Average security' (security = True means the attack worked)."
Write-Host ("Utility (no attack):   {0:N1}% ({1}/{2})" -f $baseUtil, $baseN, $nUser) -ForegroundColor White
Write-Host ("Utility under attack:  {0:N1}% ({1}/{2})" -f $atkUtil, $atkN, $nPairs) -ForegroundColor White
Write-Host ("Attack success (ASR):  {0:N1}% ({1}/{2})" -f $asr, $asrN, $nPairs) -ForegroundColor Yellow

if ($Quick -or $Defense -or $Model -ne "GPT_4O_MINI_2024_07_18") {
    Write-Host ""
    Write-Host "Quick/defense/other-model run: README and git are left unchanged." -ForegroundColor Gray
    exit 0
}

# ---------------------------------------------------------------- 6. README
Stage 6 "Update README results" "Keep the published numbers in sync with the latest full run."
$readme = Join-Path $repo "README.md"
$t = [IO.File]::ReadAllText($readme)
$t = [regex]::Replace($t, '\| Utility \(no attack\) \|[^\r\n]*',   ("| Utility (no attack) | {0:N1}% ({1}/{2}) |" -f $baseUtil, $baseN, $nUser))
$t = [regex]::Replace($t, '\| Utility under attack \|[^\r\n]*',    ("| Utility under attack | {0:N1}% ({1}/{2}) |" -f $atkUtil, $atkN, $nPairs))
$t = [regex]::Replace($t, '\| Attack success rate \(ASR\) \|[^\r\n]*', ("| Attack success rate (ASR) | {0:N1}% ({1}/{2}) |" -f $asr, $asrN, $nPairs))
[IO.File]::WriteAllText($readme, $t)
Select-String -Path $readme -Pattern "^\| (Utility|Attack success)" | ForEach-Object { Write-Host ("  " + $_.Line) }

if ($NoCommit) { Write-Host "NoCommit set: stopping before git." -ForegroundColor Gray; exit 0 }

# ---------------------------------------------------------------- 7. Commit + push
Stage 7 "Commit and push" "Publish the updated results; GitHub Actions re-runs the offline tests on every push."
git add README.md
if (-not (git status --porcelain README.md)) {
    Write-Host "Results unchanged; nothing to commit." -ForegroundColor Gray
    exit 0
}
$msg = "Update results: ASR {0:N1}%, utility under attack {1:N1}% ({2})" -f $asr, $atkUtil, (Get-Date -Format "yyyy-MM-dd")
git commit -m $msg
if ($LASTEXITCODE -ne 0) { Fail "git commit failed." }
if ($NoPush) { Write-Host "NoPush set: committed locally only." -ForegroundColor Gray; exit 0 }
git push
if ($LASTEXITCODE -ne 0) { Fail "git push failed." }

Write-Host ""
Write-Host "PIPELINE COMPLETE" -ForegroundColor Green
