HEERBench – C11 supplementary skills experiment

Extract this archive into your existing repository root, not a new repository.
No core HEERBench files are replaced and no extra Python dependencies are needed.
The earlier judge_extras/c11_deepseek_high import, judges.json, colleague judge
results and main judge pool must be present. The existing v103 rubric, judge
profiles and extra-judges runner are reused. The import verifies that all new
question/condition keys and the grading contracts agree with both earlier arms.

PowerShell commands (from repository root):

$hb = ".\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
$X = "judge_extras"
$extra = "scripts/heerbench_extra_judges.py"
$AllJudges = @("gpt6_luna_judge", "claude_opus5_high", "gpt6_astra_high")

# Import only the new arm. No API calls.
& $hb scripts/import_c11_skills.py

# Existing judge profiles; same synchronous execution and retry rules as before.
foreach ($j in $AllJudges) {
    & $hb $extra run --items "$X/c11_deepseek_skills/items.jsonl" --config "$X/judges.json" --judge $j --concurrency 10 --out "$X/colleague_skills_$j"
    if ($LASTEXITCODE -ne 0) { throw "Skills judging failed: $j" }
}

# Check outcomes, retaining exhausted failures and valid unscorable judgements.
foreach ($j in $AllJudges) {
    Get-Content "$X/colleague_skills_$j/summary.json"
}

# All new analyses, reusing existing ratings, with ABF and E conditions separate.
& $hb scripts/report_c11_skills.py --include-main --bootstrap 1000 --out reports/c11_deepseek_skills

# Archive the resulting offline reports for analysis.
Compress-Archive -Path "reports/c11_deepseek_skills" -DestinationPath "HEERBench_C11_skills_reports.zip" -Force

The --include-main flag also compares the original benchmark's DeepSeek V4 Flash
C11 outputs, using pool/items.jsonl, pool/baseline_ratings.jsonl and the saved Opus
and Astra ratings. Omit this flag if those existing files are unavailable; the
three colleague arms remain comparable. The previous two-arm import must exist.
If the original frozen segment was moved, supply --source-segment with its actual
location to import_c11_skills.py. An existing nonempty import/report output is
never overwritten: reuse imported items, or choose a fresh report output folder.
The judge runner can resume its original output folder. Do not reset failed tasks.

Reports:
  coverage.csv – scorable/failed/unscorable/missing counts per arm, judge and cell
  judge_agreement.csv – criterion-level agreement, kappa and directional metrics
  skills_execution_summaries.json – counts and recorded costs for the new runs
  main/paired_stage_scores.csv – paired condition effects, separately A, B, F and
    E1/E2/E3; per-judge and all-judge matched intersections; bootstrap intervals
  main/paired_answer_scores.csv – the matched question-level scores and effects
  main/common_stage_scores.csv – all three arms on identical scorable keys;
    also the four-configuration comparison if --include-main was specified
  sensitivity/ – the same comparisons excluding four suspect duplicate-export
    keys symmetrically across all configurations. No original answer is altered.
  */paired_notes.json – matching, resampling settings and limitations
Scores are fractions; columns ending in _pp are percentage points. Never average
B and F or the three experimental conditions. Bootstrap uses the five connected
C11 question components, not individual rubric criteria. Intervals condition on
this one scenario and fixed outputs; intervals with fewer than two contributing
components are omitted. Missing judge outputs are not counted as model errors.
The analysis uses the existing answer_score, binary_metrics and cluster_map
functions from heerbench_judge_analysis.py. Unlike the older macro bootstrap, it
resamples components for each separate stage/condition statistic. Thus these are
stage-specific conditional intervals, not necessarily identical to earlier BF
intervals. No new target-generation requests or previous judgements are repeated.

Input provenance and limits:
The supplied skill mapping documents five method modules, one assigned per
question, in two language versions. The supplied README recommends English and
no complete UMT in the skills condition. Actual runtime language, insertion
method, model/provider details and verified parent inputs are not documented.
DeepSeek V4 Flash/high is a carried-forward labeling assumption from the earlier
colleague runs; confirm that assumption for publication when possible. The actual
skill inclusion must not be inferred from the intended design. All 74 supplied
answer texts are preserved byte-for-byte. B002/E1 and B003/E1 in the skills arm
have identical text. The earlier no-UMT anomaly concerns B009/E3 and F009/E3.
The sensitivity analysis excludes all four keys; the main analysis keeps them.

IMPORTANT: The author-supplied Skills.zip documentation says the release and
handling authorization for these derivative texts has not been checked. Keep the
archive and imported data local; do not commit them to a public repository without
clearance. The judge contract contains only the previously used benchmark source
material, rubric and candidate answer, never the supplied skill documents or
assignment metadata. Verify authorization of candidate answers for the external
judge APIs before running them. No new skill material is generated by this add-on.

Validation: the import was exercised with the actual three answer archives in a
locally reconstructed copy of HEERBench with the v103 evidence-ID patch and the
post-generation toolkit. Both old contracts and all 74 new observation keys
matched. The reporting code was exercised with synthetic saved judge verdicts
and simulated missing/unscorable cases, including --include-main. No paid API
calls were made; the user's actual Windows installation and live saved ratings
remain unverified. The synthetic verdicts are not included in this package.
