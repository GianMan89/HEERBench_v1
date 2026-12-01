<#
Finish the original Luna judging without changing frozen model settings.

Run one step at a time from PowerShell:
  .\scripts\finish_luna.ps1 -Step status
  .\scripts\finish_luna.ps1 -Step cancel
  .\scripts\finish_luna.ps1 -Step prepare
  .\scripts\finish_luna.ps1 -Step run -Concurrency 5 -MaxRequests 10
  .\scripts\finish_luna.ps1 -Step run -Concurrency 10
  .\scripts\finish_luna.ps1 -Step failures
  .\scripts\finish_luna.ps1 -Step report

Stop other HEERBench processes before cancel, prepare, or run. Repeat cancel
until the old batches have been collected. This script never resets attempts,
recovers a request, or changes an existing judge verdict.
#>
[CmdletBinding()]
param(
    [ValidateSet("status", "cancel", "prepare", "run", "failures", "report")]
    [string]$Step = "status",
    [string]$Study = "conference_v103_r1",
    [ValidateRange(1, 2147483647)]
    [int]$Concurrency = 10,
    [ValidateRange(1, 2147483647)]
    [int]$MaxRequests,
    [ValidateRange(1, 10000)]
    [int]$FailureLimit = 50,
    [string]$ReportOut
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$hb = Join-Path $repoRoot ".venv\Scripts\python.exe"
$excludedModels = @("muse_spark13", "minimax_m3", "gemini31_pro")
if (-not (Test-Path -LiteralPath $hb)) {
    throw "Python was not found at $hb. Use the repository's Windows virtual environment."
}

function Invoke-Heerbench {
    param([string[]]$Arguments)
    & $hb -m heerbench @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "HEERBench command failed (exit $LASTEXITCODE). Stop here and inspect the message above."
    }
}

function Read-StudyStatus {
    $statusText = & $hb -m heerbench status --study $Study
    if ($LASTEXITCODE -ne 0) { throw "Could not read study status." }
    return (($statusText -join [Environment]::NewLine) | ConvertFrom-Json)
}

function Get-UnresolvedBatches {
    param($Status)
    foreach ($segment in $Status.segments) {
        foreach ($batch in $segment.batches) {
            if ($batch.state -in @("submitted", "collecting", "submitting", "uncertain")) {
                [PSCustomObject]@{
                    Segment = $segment.segment
                    State = $batch.state
                    Submission = $batch.local_submission_id
                    ProviderBatch = $batch.provider_batch_id
                }
            }
        }
    }
}

function Assert-BatchesCollected {
    param($Status)
    $open = @(Get-UnresolvedBatches -Status $Status)
    if ($open.Count -gt 0) {
        $open | Format-Table -AutoSize | Out-Host
        if (@($open | Where-Object { $_.State -in @("submitting", "uncertain") }).Count -gt 0) {
            throw "An old batch submission is unconfirmed. Reconcile its provider batch ID before continuing; do not reset its tasks."
        }
        throw "Old batches are still unresolved. Repeat -Step cancel until they are collected."
    }
}

# This audit opens SQLite in read-only mode and does not print prompts, answers,
# credentials, or full provider errors. The native CLI remains the writer.
$auditProgram = @'
import json, sqlite3, sys
from collections import Counter, defaultdict
from pathlib import Path

payload = json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))
counts = defaultdict(Counter)
failures = []
for entry in payload['segments']:
    folder = Path(entry['segment'])
    allowed = set(entry['models'])
    cfg = json.loads((folder / 'config.frozen.json').read_text(encoding='utf-8-sig'))
    planned = {}
    for line in (folder / 'plan.jsonl').read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        plan = json.loads(line)
        if plan['model_id'] in allowed:
            planned[plan['request_id']] = plan
            counts[plan['model_id']]['planned'] += 1
    db_path = (folder / 'journal.sqlite').resolve()
    if not db_path.exists():
        for plan in planned.values():
            counts[plan['model_id']]['generation_open'] += 1
        continue
    db = sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    generated = {}
    known_generations = set()
    judged = Counter()
    try:
        rows = db.execute('SELECT id,kind,state,attempts,plan,error,updated,result IS NOT NULL AS has_result FROM tasks')
        for row in rows:
            plan = json.loads(row['plan'])
            model = plan['model_id']
            if model not in allowed:
                continue
            if row['kind'] == 'generation':
                known_generations.add(row['id'])
                if row['state'] == 'succeeded':
                    counts[model]['generated'] += 1
                    generated[row['id']] = model
                elif row['state'] in {'pending', 'running', 'submitted', 'uncertain'}:
                    counts[model]['generation_open'] += 1
                else:
                    counts[model]['generation_failed'] += 1
                continue
            if (row['kind'] != 'judge' or plan.get('judge_role') != 'primary'
                    or plan.get('executor_id') != cfg['judge']['primary']):
                continue
            counts[model]['prepared'] += 1
            judged[plan['generation_request_id']] += 1
            if row['state'] == 'succeeded':
                counts[model]['scorable'] += 1
            elif row['state'] in {'pending', 'running', 'submitted', 'uncertain'}:
                counts[model]['judge_open'] += 1
            elif row['state'] == 'unscorable':
                counts[model]['unscorable'] += 1
            else:
                counts[model]['judge_failed'] += 1
            if row['state'] in {'failed', 'blocked', 'uncertain', 'unscorable'}:
                error = json.loads(row['error']) if row['error'] else {}
                error = error if isinstance(error, dict) else {}
                kind = error.get('kind', '')
                code = error.get('code', '')
                http = error.get('http_status')
                remaining = row['attempts'] < 3 and not row['has_result']
                recoverable_state = row['state'] in {'failed', 'blocked', 'uncertain'}
                transport = (kind in {'transport', 'interrupted_request', 'batch_unfinished'}
                    or (kind == 'http' and (http in {408, 429} or isinstance(http, int) and http >= 500))
                    or code in {'batch_expired', 'batch_cancelled'})
                failures.append({
                    'updated': row['updated'], 'segment': str(folder), 'model': model,
                    'request_id': row['id'], 'question': plan['question_id'],
                    'condition': plan['condition'], 'state': row['state'],
                    'attempts': row['attempts'], 'error_kind': kind or code,
                    'http_status': http, 'stored_result': bool(row['has_result']),
                    'transport_recovery_candidate': bool(remaining and recoverable_state and transport),
                })
    finally:
        db.close()
    for task_id, plan in planned.items():
        if task_id not in known_generations:
            counts[plan['model_id']]['generation_open'] += 1
    for task_id, model in generated.items():
        if judged[task_id] == 0:
            counts[model]['not_prepared'] += 1
        elif judged[task_id] > 1:
            counts[model]['duplicate_primary'] += judged[task_id] - 1

fields = ['planned', 'generated', 'generation_open', 'generation_failed', 'prepared',
          'scorable', 'judge_open', 'judge_failed', 'unscorable', 'not_prepared', 'duplicate_primary']
models = [{'model': model, **{key: count[key] for key in fields}}
          for model, count in sorted(counts.items())]
totals = {key: sum(row[key] for row in models) for key in fields}
failures.sort(key=lambda row: (row['updated'], row['request_id']), reverse=True)
print(json.dumps({'models': models, 'totals': totals, 'failure_count': len(failures),
                  'failures': failures[:int(sys.argv[1])]}, ensure_ascii=True))
'@

function Read-BaselineAudit {
    param($Entries)
    $OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $auditEntries = @($Entries | ForEach-Object {
        @{ segment = $_.Segment; models = @($_.Models) }
    })
    $payload = @{ segments = $auditEntries } | ConvertTo-Json -Depth 6 -Compress
    $auditText = $payload | & $hb -c $auditProgram $FailureLimit
    if ($LASTEXITCODE -ne 0) { throw "Could not read baseline journal metadata." }
    return (($auditText -join [Environment]::NewLine) | ConvertFrom-Json)
}

Push-Location -LiteralPath $repoRoot
try {
    $status = Read-StudyStatus
    $retainedEntries = @(
        foreach ($segment in $status.segments) {
            $cfg = Get-Content -LiteralPath (Join-Path $segment.segment "config.frozen.json") -Raw -Encoding UTF8 | ConvertFrom-Json
            $selectedModels = @($cfg.models.id | Where-Object { $_ -notin $excludedModels })
            if ($selectedModels.Count -eq 0) { continue }
            $primary = @($cfg.judge_models | Where-Object { $_.id -eq $cfg.judge.primary }) | Select-Object -First 1
            [PSCustomObject]@{
                Segment = $segment.segment
                Models = $selectedModels
                IsLuna = ($null -ne $primary -and $primary.model -match '^gpt-6-luna(?:$|-)')
            }
        }
    )
    $models = @($retainedEntries | ForEach-Object { $_.Models } | Sort-Object -Unique)
    if ($models.Count -eq 0) { throw "No retained models were found in $Study." }

    switch ($Step) {
        "status" {
            $audit = Read-BaselineAudit -Entries $retainedEntries
            $audit.models | Format-Table model, planned, generated, prepared, scorable, not_prepared, judge_open, judge_failed, unscorable -AutoSize
            Write-Host "Totals (primary judge only):"
            $audit.totals | Format-List
            $open = @(Get-UnresolvedBatches -Status $status)
            Write-Host "Unresolved batches in the whole study: $($open.Count)"
            $open | Format-Table -AutoSize
        }
        "cancel" {
            Invoke-Heerbench -Arguments @("judge", "--study", $Study, "--cancel-batches")
            $open = @(Get-UnresolvedBatches -Status (Read-StudyStatus))
            if ($open.Count -gt 0) {
                $open | Format-Table -AutoSize
                if (@($open | Where-Object { $_.State -in @("submitting", "uncertain") }).Count -gt 0) {
                    Write-Warning "An unconfirmed batch needs its provider ID reconciled. Repeating cancel cannot resolve an unknown submission."
                }
                Write-Host "Repeat -Step cancel for known pending batches until they are collected; status alone does not collect results."
            } else {
                Write-Host "No unresolved batches remain. Next: -Step prepare."
            }
        }
        "prepare" {
            Assert-BatchesCollected -Status $status
            if (@($retainedEntries | Where-Object { -not $_.IsLuna }).Count -gt 0) {
                throw "A retained segment has a primary judge other than GPT-6 Luna. Inspect its frozen configuration before preparing Luna work."
            }
            $accepted = $null
            foreach ($entry in $retainedEntries) {
                $approvalPath = Join-Path $entry.Segment "judge_approval.json"
                $heldoutPath = Join-Path $entry.Segment "judge_validation_heldout.json"
                if (-not ((Test-Path -LiteralPath $approvalPath) -and (Test-Path -LiteralPath $heldoutPath))) { continue }
                $approvalRecord = Get-Content -LiteralPath $approvalPath -Raw -Encoding UTF8 | ConvertFrom-Json
                $heldoutRecord = Get-Content -LiteralPath $heldoutPath -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($approvalRecord.decision -eq "approved" -and $heldoutRecord.split -eq "heldout" -and $heldoutRecord.n_answers -gt 0) {
                    $accepted = @{ Approval = $approvalPath; Heldout = $heldoutPath }
                    break
                }
            }
            if ($null -eq $accepted) {
                throw "No accepted Luna approval and held-out report were found in retained segments. Reuse your actual accepted files with the native judge-prepare CLI."
            }
            # The existing CLI verifies that the saved acceptance matches each
            # frozen Luna configuration. Existing judge rows are retained.
            $command = @("judge-prepare", "--study", $Study, "--models") + $models + @(
                "--approval", $accepted.Approval, "--heldout-report", $accepted.Heldout
            )
            Invoke-Heerbench -Arguments $command
            Write-Host "Preparation finished. Next: -Step run -Concurrency 5 -MaxRequests 10."
        }
        "run" {
            Assert-BatchesCollected -Status $status
            if (@($retainedEntries | Where-Object { -not $_.IsLuna }).Count -gt 0) {
                throw "A retained segment has a primary judge other than GPT-6 Luna. Inspect it before running this baseline helper."
            }
            $command = @("judge", "--study", $Study, "--models") + $models + @(
                "--resume-only", "--transport", "standard", "--concurrency", "$Concurrency"
            )
            if ($PSBoundParameters.ContainsKey("MaxRequests")) {
                $command += @("--max-requests", "$MaxRequests")
            }
            Invoke-Heerbench -Arguments $command
            Write-Host "Inspect -Step status afterwards. Resume with -Step run; completed judgments are retained."
        }
        "failures" {
            $audit = Read-BaselineAudit -Entries $retainedEntries
            Write-Host "Showing $(@($audit.failures).Count) of $($audit.failure_count) failed/blocked/uncertain/unscorable primary judgments, most recent first."
            $audit.failures | Format-List model, question, condition, state, attempts, error_kind, http_status, stored_result, transport_recovery_candidate, segment, request_id
            Write-Host "Candidate flags only: resolve all old batches and inspect the provider error before explicit recovery. This command changes nothing."
            Write-Host "A judge at three attempts, an unscorable verdict, or any stored judge result is not recovered by the existing recover command."
        }
        "report" {
            $audit = Read-BaselineAudit -Entries $retainedEntries
            if ($audit.totals.generation_open -gt 0 -or $audit.totals.judge_open -gt 0 -or $audit.totals.not_prepared -gt 0 -or @(Get-UnresolvedBatches -Status $status).Count -gt 0) {
                Write-Warning "The study still has unfinished or unprepared work. This export is an interim report; inspect -Step status before treating it as final."
            }
            if (-not $ReportOut) { $ReportOut = "reports/${Study}_luna_baseline" }
            $command = @("report", "--study", $Study, "--models") + $models + @("--out", $ReportOut, "--plots")
            Invoke-Heerbench -Arguments $command
        }
    }
}
finally {
    Pop-Location
}
